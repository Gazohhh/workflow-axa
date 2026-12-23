"""T2 of docs/plans/2026-12-21-auto-time-and-task-logging: the tracker hook started the way the host starts it, with the
exact command registered in hooks/hooks.json (`python -X utf8 -I`, the event as JSON on standard input, the machine
folder in a temporary place), against a fake Clockify server on this machine. Nothing here reaches the real Clockify."""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from test_approval_hook import ROOT, Rows

KEY = "SECRET-KEY-do-not-leak-123"
TASK = "2026-12-21-vat-rounding"
WORKSPACE, USER = "ws1", "u1"


class FakeServer:
    """A Clockify look-alike: it records every request and keeps one running entry. `mode` may be `hang` (never
    answers within the hook's limits) or `error` (HTTP 500)."""

    def __init__(self, mode: str = "ok") -> None:
        self.mode = mode
        self.redirect_to = ""
        self.requests: list[dict] = []
        self.entries: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def respond(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"null") if length else None
                outer.requests.append({"method": self.command, "path": self.path, "key": self.headers.get("X-Api-Key"),
                                       "body": body})
                if outer.mode == "hang":
                    time.sleep(30)
                if outer.redirect_to:
                    self.send_response(302)
                    self.send_header("Location", outer.redirect_to)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if outer.mode == "error":
                    self.send(500, {"message": "boom"})
                    return
                self.send(*outer.answer(self.command, self.path, body))

            def send(self, code: int, data) -> None:
                raw = json.dumps(data).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            do_GET = do_POST = do_PATCH = respond

        class Quick(ThreadingHTTPServer):
            daemon_threads = True
            block_on_close = False

        self.httpd = Quick(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def answer(self, method: str, path: str, body):
        if path == "/user":
            return 200, {"id": USER, "activeWorkspace": WORKSPACE, "name": "Test"}
        if path.startswith(f"/workspaces/{WORKSPACE}/projects"):
            return 200, [{"id": "p-kemwell", "name": "Kemwell"}, {"id": "p-work", "name": "Work"}]
        if method == "GET" and "in-progress=true" in path:
            running = [e for e in self.entries if "end" not in e["timeInterval"]]
            return 200, running[:1]
        if method == "GET" and "/time-entries?" in path:
            return 200, self.entries
        if method == "POST" and path.endswith("/time-entries"):
            entry = {"id": f"e{len(self.entries) + 1}", "projectId": body["projectId"],
                     "description": body["description"], "timeInterval": {"start": body["start"]}}
            if "end" in body:
                entry["timeInterval"]["end"] = body["end"]
            self.entries.append(entry)
            return 201, entry
        if method == "PATCH":
            for entry in self.entries:
                if "end" not in entry["timeInterval"]:
                    entry["timeInterval"]["end"] = body["end"]
            return 200, {}
        return 404, {}

    def calls(self, method: str) -> list[dict]:
        return [r for r in self.requests if r["method"] == method]

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def registered(event: str) -> list[dict]:
    groups = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"].get(event, [])
    return [h for g in groups for h in g["hooks"] if "tracker.py" in h["command"]]


class HookProcessCase(unittest.TestCase):

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.repo = self.base / "kemwell-shop"
        (self.repo / ".git").mkdir(parents=True)
        (self.repo / "docs/plans" / TASK).mkdir(parents=True)
        (self.repo / "docs/plans" / TASK / "PLAN.md").write_text(
            "# Round VAT per line\n\n## Current checkpoint\n- Updated / phase: 2026-12-21; implementing\n",
            encoding="utf-8")
        self.home = self.base / "home"
        self.settings = self.base / "settings.json"
        self.log = self.base / "hook.log"
        self.server = FakeServer()
        self.addCleanup(self.server.close)
        rows = Rows().router()
        rows.owner(f"pick up docs/plans/{TASK}")
        self.transcript = self.base / "s1.jsonl"
        rows.write(self.transcript)
        self.connect("auto")

    def connect(self, clockify: str | None) -> None:
        tracking = {"clockify": {"mode": clockify}, "map": {"kemwell": "Kemwell"}, "default": "Work"} \
            if clockify else {}
        self.settings.write_text(json.dumps({"tracking": tracking}), encoding="utf-8")

    def command(self, event: str) -> list[str]:
        found = registered(event)
        self.assertEqual(len(found), 1, f"{event} must register hooks/tracker.py exactly once")
        self.assertLessEqual(found[0]["timeout"], 15)
        return shlex.split(found[0]["command"].replace("${CLAUDE_PLUGIN_ROOT}", ROOT.as_posix()))

    def run_hook(self, event: str, payload: dict | str | None = None, url: str | None = None,
                 timeout: float = 40, extra_env: dict | None = None) -> subprocess.CompletedProcess:
        data = payload if isinstance(payload, str) else json.dumps(
            payload if payload is not None else {"hook_event_name": event, "session_id": "s1", "cwd": str(self.repo),
                                                 "transcript_path": str(self.transcript),
                                                 "prompt": "private words about the customer"})
        env = {**os.environ, "WORKFLOW_AXA_HOME": str(self.home), "WORKFLOW_AXA_SETTINGS": str(self.settings),
               "WORKFLOW_AXA_HOOK_LOG": str(self.log), "CLOCKIFY_API_KEY": KEY,
               "WORKFLOW_AXA_CLOCKIFY_URL": url or self.server.url, "WORKFLOW_AXA_GATE_CACHE": str(self.base / "gate"), **(extra_env or {})}
        return subprocess.run(self.command(event), input=data, capture_output=True, text=True, encoding="utf-8",
                              env=env, timeout=timeout)

    def log_lines(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines() if x.strip()]

    def everything_written(self) -> str:
        files = [p for folder in (self.home, self.base / "gate") for p in folder.rglob("*") if p.is_file()]
        return " ".join(p.read_text(encoding="utf-8", errors="replace") for p in files) + \
            (self.log.read_text(encoding="utf-8") if self.log.exists() else "")


class RegisteredHook(HookProcessCase):

    def test_the_three_events_register_the_tracker_once_each_and_existing_groups_stay(self):
        for event in ("UserPromptSubmit", "Stop", "SessionEnd"):
            with self.subTest(event=event):
                self.assertEqual(len(registered(event)), 1)
        hooks = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]
        commands = [h["command"] for groups in hooks.values() for g in groups for h in g["hooks"]]
        for script in ("duplicate_skills.py", "approval.py", "phase_gate.py"):
            self.assertTrue(any(script in c for c in commands), script)
        self.assertEqual(len([c for c in commands if "phase_gate.py" in c]), 2)

    def test_a_prompt_starts_one_timer_and_prints_nothing(self):
        done = self.run_hook("UserPromptSubmit")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(len(self.server.calls("POST")), 1)
        start = self.server.calls("POST")[0]
        self.assertEqual((start["body"]["projectId"], start["body"]["description"]), ("p-kemwell", "Round VAT per line"))
        self.assertEqual(start["key"], KEY)
        self.assertEqual(self.log_lines(), [])

    def test_a_second_prompt_adds_no_entry_and_costs_one_call(self):
        self.run_hook("UserPromptSubmit")
        before = len(self.server.requests)
        self.run_hook("UserPromptSubmit")
        self.assertEqual(len(self.server.requests) - before, 1)
        self.assertEqual(len(self.server.entries), 1)

    def test_the_key_and_the_prompt_text_are_written_nowhere(self):
        self.run_hook("UserPromptSubmit")
        self.run_hook("Stop")
        text = self.everything_written()
        self.assertNotIn(KEY, text)
        self.assertNotIn("private words", text)

    def test_a_turn_end_then_the_session_end_stops_the_entry(self):
        self.run_hook("UserPromptSubmit")
        self.run_hook("Stop")
        self.run_hook("SessionEnd")
        self.assertIn("end", self.server.entries[0]["timeInterval"])


class NothingConnected(HookProcessCase):

    def test_with_no_service_connected_the_hook_exits_at_once_without_a_call_or_output(self):
        for settings in (None, "not json", "[]", '{"tracking": {}}', '{"css": "on"}'):
            with self.subTest(settings=settings):
                if settings is None:
                    self.settings.unlink()
                else:
                    self.settings.write_text(settings, encoding="utf-8")
                started = time.monotonic()
                done = self.run_hook("UserPromptSubmit")
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
                self.assertEqual(self.server.requests, [])
                self.assertFalse((self.home / "tracker").exists())
                self.assertLess(time.monotonic() - started, 5)

    def test_ask_mode_makes_no_call_either(self):
        self.connect("ask")
        done = self.run_hook("UserPromptSubmit")
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertEqual(self.server.requests, [])

    def test_a_missing_key_means_no_call_and_no_noise(self):
        env = {k: v for k, v in os.environ.items() if k != "CLOCKIFY_API_KEY"}
        env.update({"WORKFLOW_AXA_HOME": str(self.home), "WORKFLOW_AXA_SETTINGS": str(self.settings),
                    "WORKFLOW_AXA_HOOK_LOG": str(self.log), "WORKFLOW_AXA_CLOCKIFY_URL": self.server.url})
        payload = json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(self.repo),
                              "transcript_path": str(self.transcript)})
        done = subprocess.run(self.command("UserPromptSubmit"), input=payload, capture_output=True, text=True,
                              encoding="utf-8", env=env, timeout=40)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.server.requests, [])


class WhenClockifyMisbehaves(HookProcessCase):

    def test_a_server_that_never_answers_ends_the_run_inside_the_hook_limit(self):
        self.server.mode = "hang"
        started = time.monotonic()
        done = self.run_hook("UserPromptSubmit")
        self.assertLess(time.monotonic() - started, 14)
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        codes = [e["code"] for e in self.log_lines() if e.get("hook") == "tracker"]
        self.assertEqual(codes, ["clockify-failed"])
        self.assertNotIn(KEY, self.everything_written())

    def test_a_server_error_is_one_log_line_and_no_half_written_entry(self):
        self.server.mode = "error"
        done = self.run_hook("UserPromptSubmit")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([e["code"] for e in self.log_lines()], ["clockify-failed"])
        self.assertEqual(self.server.entries, [])

    def test_a_refused_connection_is_one_log_line(self):
        done = self.run_hook("UserPromptSubmit", url="http://127.0.0.1:9")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([e["code"] for e in self.log_lines()], ["clockify-failed"])

    def test_garbage_on_standard_input_exits_cleanly(self):
        for text in ("", "not json", "[1, 2]", '"x"', "{}"):
            with self.subTest(text=text):
                done = self.run_hook("UserPromptSubmit", payload=text)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_a_redirect_is_not_followed_and_the_key_is_not_sent_on(self):
        elsewhere = FakeServer()
        self.addCleanup(elsewhere.close)
        self.server.redirect_to = elsewhere.url + "/user"
        self.run_hook("UserPromptSubmit")
        self.assertEqual(elsewhere.requests, [])
        self.assertEqual([e["code"] for e in self.log_lines()], ["clockify-failed"])


if __name__ == "__main__":
    unittest.main()
