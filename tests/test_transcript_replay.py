"""Replay corpus: synthetic transcripts in the shapes of past incidents (tests/fixtures/transcripts), each replayed
through hooks/approval.py against a fresh project holding one current-format offer, with its expected decision.

Fixtures are hand-built from the message shapes the plan records document (2026-11-17 approval-button-unpause,
2026-11-24 approval-hook-fixes, 2026-11-27 retro-fixes, 2026-12-05 retro-bare-skin-session) and the builders in
tests/test_approval_hook.py; no session content. cases.json lists each case: its transcript, the incident class, the
record that documents the shape, the tool call, the expected decision ("allow" or {"deny": fragment}), the runner
("process" for the host's way, "in-process" through tests/hook_harness.py) and, for a decision the hook gets wrong
today, `known_bug`: that case is an expected failure until the hook is fixed.

Rows carry no uuid or timestamp; the replay adds rising ones. Placeholders inside any string or key are replaced:
{{TASK}}, {{OFFER_ID}}, {{OFFER_TEXT}} (the `record.py offer present` output), {{OFFER_QUESTION}} (its --question
variant)."""
from __future__ import annotations

import datetime as dt
import json
import tempfile
import time
import unittest
from pathlib import Path

from hook_harness import InProcessHook, run_subprocess
from test_approval_hook import OFFER, TASK, offers

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "transcripts"
CASES = json.loads((FIXTURES / "cases.json").read_text(encoding="utf-8"))
START = time.time() + 600


def substitute(value, table: dict[str, str]):
    if isinstance(value, str):
        for name, text in table.items():
            value = value.replace(name, text)
        return value
    if isinstance(value, list):
        return [substitute(v, table) for v in value]
    if isinstance(value, dict):
        return {substitute(k, table): substitute(v, table) for k, v in value.items()}
    return value


class TranscriptReplay(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.repo = self.base / "repo"
        (self.repo / ".git").mkdir(parents=True)
        (self.repo / "src").mkdir()
        (self.repo / "src/vat.ts").write_text("export const vat = 1;\n", encoding="utf-8")
        (self.repo / "src/a.ts").write_text("a\n", encoding="utf-8")
        self.folder = self.repo / "docs/plans" / TASK
        self.folder.mkdir(parents=True)
        (self.folder / "PLAN.md").write_text("# VAT\n\n## Current checkpoint\n- Status: x\n", encoding="utf-8")
        self.offer = offers.create(self.folder, OFFER)  # current presentation format
        (self.base / "sessions").mkdir()
        self.cache, self.home = self.base / "cache", self.base / "axa-home"
        self.settings = self.base / "settings.json"

    def transcript(self, name: str) -> Path:
        table = {"{{TASK}}": TASK, "{{OFFER_ID}}": str(self.offer["id"]),
                 "{{OFFER_TEXT}}": offers.presentation(self.offer, self.folder),
                 "{{OFFER_QUESTION}}": offers.presentation(self.offer, self.folder, question=True)}
        rows = []
        for n, line in enumerate((FIXTURES / name).read_text(encoding="utf-8").splitlines()):
            row = substitute(json.loads(line), table)
            row.setdefault("uuid", f"r{n}")
            row.setdefault("timestamp", dt.datetime.fromtimestamp(START + n, dt.timezone.utc)
                           .isoformat(timespec="milliseconds").replace("+00:00", "Z"))
            rows.append(row)
        path = self.base / "sessions" / "s-replay.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        return path

    def event(self, case: dict, transcript: Path) -> dict:
        call = case["call"]
        if call["tool"] in ("Bash", "PowerShell"):
            data = {"command": call["command"]}
        else:
            data = {"file_path": str(self.repo / call["file"]), "old_string": "1", "new_string": "2"}
        return {"hook_event_name": "PreToolUse", "tool_name": call["tool"], "tool_input": data, "cwd": str(self.repo),
                "transcript_path": str(transcript)}

    def replay(self, case: dict):
        event = self.event(case, self.transcript(case["transcript"]))
        if case["runner"] == "process":
            reason = run_subprocess(event, self.cache, self.settings, self.home)
        else:
            reason = InProcessHook(self.cache, self.settings, self.home)(event)
        if case["expect"] == "allow":
            self.assertIsNone(reason, f"{case['name']}: expected allow")
        else:
            self.assertIsNotNone(reason, f"{case['name']}: expected a refusal")
            self.assertIn(case["expect"]["deny"], reason)


def make_test(case: dict):
    def test(self):
        self.replay(case)
    test.__doc__ = f"{case['incident']} ({case['source']})" + (f". KNOWN BUG: {case['known_bug']}"
                                                                  if case.get("known_bug") else "")
    return unittest.expectedFailure(test) if case.get("known_bug") else test


for _case in CASES:
    setattr(TranscriptReplay, "test_" + _case["name"].replace("-", "_"), make_test(_case))


class CorpusShape(unittest.TestCase):

    def test_every_fixture_is_listed_and_every_case_is_well_formed(self):
        listed = {c["transcript"] for c in CASES}
        self.assertEqual(listed, {p.name for p in FIXTURES.glob("*.jsonl")})
        for case in CASES:
            with self.subTest(case["name"]):
                self.assertIn(case["runner"], ("process", "in-process"))
                self.assertTrue(case["expect"] == "allow" or set(case["expect"]) == {"deny"})
                for line in (FIXTURES / case["transcript"]).read_text(encoding="utf-8").splitlines():
                    json.loads(line)

    def test_no_fixture_carries_a_real_path_or_session_id(self):
        """Synthetic content only (AGENTS.md: no private session logs in committed fixtures)."""
        for path in FIXTURES.glob("*.jsonl"):
            text = path.read_text(encoding="utf-8")
            with self.subTest(path.name):
                for marker in ("C:\\\\Users", "C:/Users", "/home/", "D:\\\\", "D:/", ".claude/projects", "sessionId"):
                    self.assertNotIn(marker, text)


if __name__ == "__main__":
    unittest.main()
