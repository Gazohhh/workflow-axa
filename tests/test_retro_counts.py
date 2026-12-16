import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


READER = Path(__file__).resolve().parents[1] / "skills/retro/scripts/session_counts.py"


class SessionCounts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.claude = {"type": "user", "cwd": str(self.root), "sessionId": "c",
                       "message": {"role": "user", "content": "private text"}}
        self.codex = {"type": "session_meta", "payload": {"cwd": str(self.root), "id": "d"}}
        self.turn = {"type": "event_msg", "payload": {"type": "user_message", "message": "secret text"}}

    def run_reader(self, host, rows, *paths):
        (self.root / "a.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        result = subprocess.run([sys.executable, "-I", str(READER), host, str(self.root), str(self.root), *paths],
                                capture_output=True, text=True)
        for word in ("private", "secret", str(self.root)):
            self.assertNotIn(word, result.stdout + result.stderr)
        return result

    def test_separate_formats(self):
        for host, rows in [("claude", [self.claude]), ("codex", [self.codex, self.turn])]:
            result = self.run_reader(host, rows, "a.jsonl")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["user_messages"], 1)
            other = "codex" if host == "claude" else "claude"
            self.assertNotEqual(self.run_reader(other, rows, "a.jsonl").returncode, 0)

    def test_requires_explicit_bounded_input(self):
        for paths in [(), ("../a.jsonl",), ("a.jsonl", "a.jsonl"), ("absent.jsonl",)]:
            self.assertNotEqual(self.run_reader("claude", [self.claude], *paths).returncode, 0)
        for rows in [[], [42], [dict(self.claude, cwd=str(self.root.parent))],
                     [self.claude, self.codex], [self.claude, dict(self.claude, sessionId="x")]]:
            self.assertNotEqual(self.run_reader("claude", rows, "a.jsonl").returncode, 0)
