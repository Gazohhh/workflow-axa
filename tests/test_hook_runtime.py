"""How the hooks behave when something goes wrong (R3, R4, R5 of the 2026-12 hook audit): the legacy route fails
closed on a crash, a timeout or an unreadable answer; a malformed or forged cache entry is rebuilt from the
transcript, never trusted; the shell-command checks stay linear on long input; refusals and internal errors are
logged; and the session start names the errors logged since the previous one."""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from test_approval_hook import ROOT, ApprovalHookCase, Rows, load_hook

GATE = ROOT / "hooks/phase_gate.py"
SESSION_START = ROOT / "hooks/duplicate_skills.py"


class RuntimeCase(ApprovalHookCase):

    def setUp(self):
        super().setUp()
        own = tempfile.TemporaryDirectory()
        self.addCleanup(own.cleanup)
        self.cache = own.name  # this test's own cache, so tampering can't reach another test
        self.home = self.base / "axa-home"
        self.log = self.home / "hook.log"

    def in_process(self):
        module = load_hook()
        g = module.store  # lib/state.py: the cache folder, the signing key and the log
        for patch in (mock.patch.object(g, "CACHE_DIR", Path(self.cache)),
                      mock.patch.dict(os.environ, {"WORKFLOW_AXA_SETTINGS": str(self.settings),
                                                   "WORKFLOW_AXA_HOME": str(self.home)})):
            patch.start()
            self.addCleanup(patch.stop)
        g._HOOK_KEY.clear()
        self.addCleanup(g._HOOK_KEY.clear)
        return module

    def run_main(self, module, event) -> str | None:
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))), contextlib.redirect_stdout(out):
            self.assertEqual(module.main(), 0)
        text = out.getvalue()
        return json.loads(text)["hookSpecificOutput"]["permissionDecisionReason"] if text.strip() else None

    def logged(self) -> list[dict]:
        try:
            return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]
        except FileNotFoundError:
            return []


class ReadEvidenceFailures(RuntimeCase):
    def test_missing_spec_or_loader_cannot_supply_read_evidence(self):
        checks = self.in_process().checks
        for spec in (None, mock.Mock(loader=None)):
            with self.subTest(spec=spec), mock.patch.object(checks, "_REPLY", None), \
                    mock.patch.object(checks.importlib.util, "spec_from_file_location", return_value=spec):
                with self.assertRaises(checks.EvidenceUnavailable):
                    checks.evidence_library()
                self.assertIsNone(checks._REPLY)


class LegacyRouteFailsClosed(RuntimeCase):
    """R4: whatever goes wrong in the legacy checker's process refuses the call, shell writes included."""

    def legacy_call(self, outcome):
        module = self.in_process()
        event = self.event(Rows().router(), tool="Bash", data={"command": "rm src/vat.ts"})
        with mock.patch.object(module, "problem_for", return_value=module.LEGACY), \
                mock.patch.object(module.subprocess, "run", side_effect=outcome):
            return self.run_main(module, event)

    def test_a_crash_a_timeout_and_garbage_each_refuse(self):
        def crash(*args, **kwargs):
            return subprocess.CompletedProcess(args, 1, "", "Traceback: boom")

        def timeout(*args, **kwargs):
            raise subprocess.TimeoutExpired(args, kwargs.get("timeout"))

        def garbage(*args, **kwargs):
            return subprocess.CompletedProcess(args, 0, "not json", "")

        for outcome, fragment in ((crash, "exited with 1"), (timeout, "longer than 12 s"),
                                  (garbage, "unreadable answer")):
            with self.subTest(outcome=outcome.__name__):
                reason = self.legacy_call(outcome)
                self.assertIsNotNone(reason)
                self.assertIn("the offer checker failed", reason)
                self.assertIn(fragment, reason)

    def test_its_timeout_stays_inside_the_hosts_timeout(self):
        module = self.in_process()
        registered = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))
        host = registered["hooks"]["PreToolUse"][0]["hooks"][0]["timeout"]
        self.assertLessEqual(module.LEGACY_TIMEOUT + 5, host)

    def test_its_own_refusal_and_its_allow_pass_through(self):
        refusal = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                     "permissionDecisionReason": "legacy says no"}})
        self.assertEqual(self.legacy_call(lambda *a, **k: subprocess.CompletedProcess(a, 0, refusal, "")),
                         "legacy says no")
        self.assertIsNone(self.legacy_call(lambda *a, **k: subprocess.CompletedProcess(a, 0, "", "")))

    def test_the_legacy_checker_refuses_shell_writes_it_cannot_check(self):
        """judge() once allowed a shell write when the transcript couldn't be read, and main() allowed any Bash
        call whose check crashed."""
        folder = self.base / "unreadable.jsonl"
        folder.mkdir()
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "rm src/vat.ts"},
                 "cwd": str(self.repo), "transcript_path": str(folder)}
        done = subprocess.run([sys.executable, "-X", "utf8", "-I", str(GATE), "--hook-protocol=1"],
                              input=json.dumps(event), capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "WORKFLOW_AXA_GATE_CACHE": self.cache,
                                   "WORKFLOW_AXA_HOME": str(self.home)})
        self.assertIn("could not be read", json.loads(done.stdout)["hookSpecificOutput"]["permissionDecisionReason"])
        broken = dict(event, tool_input="not a dict", transcript_path=str(self.path))
        Rows().router().write(self.path)
        done = subprocess.run([sys.executable, "-X", "utf8", "-I", str(GATE), "--hook-protocol=1"],
                              input=json.dumps(broken), capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "WORKFLOW_AXA_GATE_CACHE": self.cache,
                                   "WORKFLOW_AXA_HOME": str(self.home)})
        self.assertIn("the phase gate failed", done.stdout)

    def test_a_skill_call_whose_check_crashes_is_refused(self):
        module = self.in_process()
        event = self.event(Rows().router(), tool="Skill", data={"skill": "workflow-execute"})
        with mock.patch.object(module, "problem_for", side_effect=RuntimeError("boom")):
            self.assertIn("the offer checker failed", self.run_main(module, event))


class CachesAreCheckedBeforeTheyAreTrusted(RuntimeCase):
    """R3: a cache entry counts only with this user's signature and the expected shape; anything else is rebuilt
    from the transcript."""

    def cache_files(self) -> list[Path]:
        return [p for p in Path(self.cache).rglob("*.json") if "home" not in p.parts]

    def test_a_forged_or_malformed_cache_never_opens_the_gate(self):
        rows = Rows().router().say("Working on it.")  # the last line is never cached, so the router line is
        self.denied(rows)  # active session, no approval: refused, and the caches are written
        files = self.cache_files()
        self.assertTrue(files, "the hook wrote no cache")
        for name, content in (("unsigned JSON", lambda p: json.dumps({"v": 1, "active": False})),
                              ("garbage", lambda p: "{{{ not json"),
                              ("a wrong signature", lambda p: "0" * 64 + "\n" + p.read_text(encoding="utf-8")
                               .partition("\n")[2].replace('"active": true', '"active": false'))):
            with self.subTest(forgery=name):
                for path in self.cache_files():
                    path.write_text(content(path), encoding="utf-8")
                self.denied(rows, "needs an approved offer")
        codes = {entry["code"] for entry in self.logged()}
        self.assertIn("cache-unsigned", codes)

    def test_a_signed_entry_of_the_wrong_shape_is_discarded(self):
        module = self.in_process()
        g = module.store
        Rows().router().say("Working on it.").write(self.path)
        self.assertTrue(module.session.scan(self.path, str(self.repo))["active"])
        cache = next(p for p in Path(self.cache).glob("*.json"))
        g.write_cache(cache, {"active": False})  # signed, but not a state
        self.assertTrue(module.session.scan(self.path, str(self.repo))["active"])
        self.assertIn("cache-malformed", {entry["code"] for entry in self.logged()})

    def test_the_key_is_made_once_and_kept(self):
        module = self.in_process()
        g = module.store
        first = g.hook_key()
        self.assertEqual(len(first), 32)
        g._HOOK_KEY.clear()
        self.assertEqual(g.hook_key(), first)
        self.assertEqual((self.home / "hook-key").read_text(encoding="ascii"), first.hex())

    def test_the_cache_version_follows_the_hook_sources(self):
        module = self.in_process()
        self.assertRegex(module.store.source_version(), r"^[0-9a-f]{16}$")
        self.assertEqual(module.session.fresh_state()["v"], module.store.source_version())


class LongCommandsStayFast(RuntimeCase):
    """R4: INDIRECT_WRITE took 9.3 s on a 15 KB `python -c` command (catastrophic backtracking). The check is now
    linear: a command 20 times longer costs about 20 times more, never 400."""

    def test_indirect_write_is_linear(self):
        module = self.in_process()
        shapes = (lambda n: "python -c " + "a -c " * n, lambda n: "python " + " -c x" * n,
                  lambda n: "py " * n + " -c write_text", lambda n: "sh " + "-a " * n + "x")
        for shape in shapes:
            with self.subTest(shape=shape(2)):
                small, large = shape(150), shape(3000)
                start = time.perf_counter()
                for _ in range(20):
                    module.indirect_write(small)
                small_s = (time.perf_counter() - start) / 20
                start = time.perf_counter()
                module.indirect_write(large)
                large_s = time.perf_counter() - start
                self.assertLess(large_s, 3.0, "a 15 KB command must not take seconds")
                self.assertLess(large_s, max(small_s, 1e-3) * 200, f"{small_s:.5f} s vs {large_s:.5f} s")

    def test_a_long_command_through_the_whole_hook_stays_inside_the_budget(self):
        command = "python -c \"" + "x = 1; " * 2200 + "\" " + "a -c " * 1500
        start = time.monotonic()
        self.run_hook(Rows().router(), tool="Bash", data={"command": command})
        self.assertLess(time.monotonic() - start, 10.0, "the host allows the call when the hook times out")


class FailuresAreLogged(RuntimeCase):
    """R5: each refusal and each internal error leaves one JSON line in the hooks' log; the next session start
    names the errors."""

    def test_a_refusal_and_an_internal_error_are_logged(self):
        self.denied(Rows().router())
        refusal = self.logged()[-1]
        self.assertEqual((refusal["hook"], refusal["tool"], refusal["decision"], refusal["code"]),
                         ("approval", "Edit", "deny", "no-offer"))
        self.assertIsInstance(refusal["ms"], int)
        reason = self.run_hook(Rows().router(), tool="Bash", data="not a dict")
        self.assertIn("the offer checker failed", reason)
        error = self.logged()[-1]
        self.assertEqual((error["decision"], error["code"]), ("deny", "internal-error"))
        self.assertIn("AttributeError", error["error"])

    def test_the_log_moves_aside_past_its_limit_and_logging_never_fails_the_hook(self):
        module = self.in_process()
        g = module.store
        self.home.mkdir(parents=True, exist_ok=True)
        self.log.write_text("x" * (g.LOG_LIMIT + 10), encoding="utf-8")
        g.log_event("approval", "Bash", "deny", "test")
        self.assertTrue((self.home / "hook.log.1").exists())
        self.assertEqual(len(self.logged()), 1)
        with mock.patch.dict(os.environ, {"WORKFLOW_AXA_HOOK_LOG": str(self.base)}):  # a folder: can't be written
            g.log_event("approval", "Bash", "deny", "test")
        with mock.patch.dict(os.environ, {"WORKFLOW_AXA_HOOK_LOG": str(self.base)}):
            self.assertIsNotNone(self.run_hook(Rows().router()))

    def test_a_new_sessions_first_prompt_before_its_transcript_exists_logs_nothing(self):
        """Live hook.log, 2026-12-10: every session start logged a phase_gate fingerprint-error FileNotFoundError,
        because the host runs UserPromptSubmit before it writes the session's .jsonl. Nothing was blocked, but the
        next session start reported hook errors that were not."""
        event = {"hook_event_name": "UserPromptSubmit", "prompt": "hi", "cwd": str(self.repo),
                 "transcript_path": str(self.base / "not-written-yet.jsonl")}
        done = subprocess.run([sys.executable, "-X", "utf8", "-I", str(GATE), "--hook-protocol=1"],
                              input=json.dumps(event), capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "WORKFLOW_AXA_GATE_CACHE": self.cache,
                                   "WORKFLOW_AXA_HOME": str(self.home), "WORKFLOW_AXA_HOOK_LOG": str(self.log)})
        self.assertEqual((done.returncode, done.stdout), (0, ""), done.stderr)
        self.assertEqual(self.logged(), [])

    def test_the_session_start_names_errors_since_the_previous_start(self):
        log = self.base / "elsewhere.log"
        env = {**os.environ, "WORKFLOW_AXA_HOOK_LOG": str(log), "CLAUDE_CONFIG_DIR": str(self.base / "no-config"),
               "CLAUDE_PLUGIN_ROOT": str(ROOT)}

        def start() -> str:
            done = subprocess.run([sys.executable, "-X", "utf8", "-I", str(SESSION_START)],
                                  input=json.dumps({"hook_event_name": "SessionStart", "cwd": str(self.repo)}),
                                  capture_output=True, text=True, encoding="utf-8", env=env)
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout

        self.assertNotIn("internal error", start())
        with open(log, "a", encoding="utf-8") as out:
            for n in range(2):
                out.write(json.dumps({"time": "t", "hook": "approval", "tool": "Bash", "decision": "deny",
                                      "code": "internal-error", "error": f"RuntimeError: boom {n}"}) + "\n")
            out.write(json.dumps({"hook": "approval", "tool": "Edit", "decision": "deny", "code": "no-offer"}) + "\n")
        note = json.loads(start())["hookSpecificOutput"]["additionalContext"]
        self.assertIn("2 internal errors", note)
        self.assertIn("boom 1", note)
        self.assertIn(str(log), note)
        self.assertNotIn("internal error", start())


if __name__ == "__main__":
    unittest.main()
