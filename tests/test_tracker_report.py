"""T9 of docs/plans/2026-12-21-auto-time-and-task-logging: `tracker.py --report today|yesterday` (R12). It prints the hours
per Clockify project for one local day and the titles of the Salt cards that are In Progress, reading only. No key, entry
id, address, description or card text beyond a cleaned title appears in it."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from test_approval_hook import ROOT
from test_tracker_clockify import KEY
from test_tracker_process import FakeServer
from test_tracker_salt import BOARD, TOKEN, FakeSaltServer

HOOKS = str(ROOT / "hooks")
if HOOKS not in sys.path:
    sys.path.insert(0, HOOKS)

from tracker_lib import recap  # noqa: E402
from tracker_lib.clockify import Budget, Clockify  # noqa: E402
from tracker_lib.config import Config  # noqa: E402
from tracker_lib.salt import Salt  # noqa: E402
from tracker_lib.state import Store  # noqa: E402

CET = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 21, 15, 0, tzinfo=CET)  # 14:00 UTC


def entry(start: str, end: str | None, project: str = "p-kemwell", description: str = "private words") -> dict:
    interval = {"start": start} if end is None else {"start": start, "end": end}
    return {"id": f"e-{start}", "projectId": project, "description": description, "timeInterval": interval}


class ReportCase(unittest.TestCase):

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.clockify, self.salt = FakeServer(), FakeSaltServer()
        self.addCleanup(self.clockify.close)
        self.addCleanup(self.salt.close)

    def config(self, clockify="auto", salt="off", board=BOARD, key=KEY) -> Config:
        return Config(clockify, salt, "follow", {}, "Work", board, key, self.base / "state", self.clockify.url,
                      self.salt.url, TOKEN)

    def run_report(self, day: str, config: Config | None = None, now: datetime = NOW) -> tuple[str, int]:
        config = config or self.config()
        scratch = Store(self.base / "scratch")
        budget = Budget()
        clockify = Clockify(config.key, config.clockify_url, scratch, budget) if config.clockify != "off" and config.key else None
        salt = Salt(config.salt_url, config.salt_token, scratch, budget) if config.salt != "off" and config.salt_url and config.salt_token else None
        lines, code = recap.report(config, clockify, salt, day, now)
        return "\n".join(lines), code


class Hours(ReportCase):

    def test_hours_per_project_for_today_with_a_running_timer_counted_up_to_now(self):
        self.clockify.entries = [entry("2026-12-21T08:00:00Z", "2026-12-21T09:30:00Z"),
                                 entry("2026-12-21T10:00:00Z", "2026-12-21T10:45:00Z", "p-work"),
                                 entry("2026-12-21T13:00:00Z", None)]
        text, code = self.run_report("today")
        self.assertEqual(code, 0)
        self.assertIn("Kemwell  2 h 30 min", text)
        self.assertIn("Work  0 h 45 min", text)
        self.assertIn("Total  3 h 15 min", text)

    def test_yesterday_counts_only_yesterdays_hours_in_the_local_day(self):
        self.clockify.entries = [entry("2026-12-20T22:30:00Z", "2026-12-20T23:30:00Z"),  # 23:30 to 00:30 local: split
                                 entry("2026-12-21T09:00:00Z", "2026-12-21T10:00:00Z")]
        text, _ = self.run_report("yesterday")
        self.assertIn("Kemwell  0 h 30 min", text)
        self.assertNotIn("Work", text)

    def test_an_entry_that_began_before_midnight_counts_only_the_part_inside_the_day(self):
        self.clockify.entries = [entry("2026-12-20T22:30:00Z", "2026-12-21T00:30:00Z")]  # 23:30 local to 01:30
        text, _ = self.run_report("today")
        self.assertIn("Kemwell  1 h 30 min", text)

    def test_a_day_without_entries_says_so(self):
        text, code = self.run_report("today")
        self.assertEqual(code, 0)
        self.assertIn("No Clockify time", text)

    def test_the_report_holds_no_description_id_key_or_address(self):
        self.clockify.entries = [entry("2026-12-21T08:00:00Z", "2026-12-21T09:00:00Z")]
        text, _ = self.run_report("today")
        for secret in ("private words", "e-2026", KEY, self.clockify.url, "p-kemwell"):
            self.assertNotIn(secret, text)

    def test_reading_only(self):
        self.clockify.entries = [entry("2026-12-21T08:00:00Z", "2026-12-21T09:00:00Z")]
        self.run_report("today")
        self.assertEqual({r["method"] for r in self.clockify.requests}, {"GET"})
        asked = [r["path"] for r in self.clockify.requests if "/time-entries?" in r["path"]]
        # one day before the window opens, so an entry that began before midnight is still returned
        self.assertTrue(asked and "start=2026-12-19T23:00:00Z" in asked[0], asked)

    def test_a_clockify_that_does_not_answer_is_said_without_the_key(self):
        self.clockify.mode = "error"
        text, code = self.run_report("today")
        self.assertEqual(code, 1)
        self.assertIn("Clockify did not answer", text)
        self.assertNotIn(KEY, text)

    def test_nothing_connected_says_so_and_calls_nothing(self):
        text, code = self.run_report("today", self.config(clockify="off"))
        self.assertEqual(code, 0)
        self.assertIn("Nothing is connected", text)
        self.assertEqual((self.clockify.requests, self.salt.requests), ([], []))


class Cards(ReportCase):

    def test_the_titles_of_the_cards_in_progress_are_listed_cleaned_and_asked_by_status(self):
        self.salt.answer = lambda name, args: (  # type: ignore[method-assign]
            json.dumps({"properties": [{"id": "p-status", "name": "Status", "options": [
                {"id": "o-prog", "name": "In Progress"}, {"id": "o-done", "name": "Done"}]}]}) if name == "get_collection" else
            json.dumps({"rows": [{"id": "c1", "title": "Round VAT per line"}, {"id": "c2", "title": "Bad\x1b[31m title\nline"}]}))
        text, _ = self.run_report("today", self.config(clockify="off", salt="auto"))
        self.assertIn("In Progress in Salt:", text)
        self.assertIn("- Round VAT per line", text)
        self.assertNotIn("\x1b", text)
        self.assertNotIn("c1", text)
        query = [a for n, a in self.salt.tools() if n == "query_rows"][0]
        self.assertEqual(query["filter"], [{"property": "p-status", "op": "is", "value": "o-prog"}])
        self.assertEqual({n for n, _ in self.salt.tools()}, {"get_collection", "query_rows"})

    def test_no_board_or_a_refusing_salt_is_said_and_never_echoed(self):
        text, _ = self.run_report("today", self.config(clockify="off", salt="auto", board=None))
        self.assertIn("No Salt board is set", text)
        self.salt.mode = "tool_error"
        text, code = self.run_report("today", self.config(clockify="off", salt="auto"))
        self.assertEqual(code, 1)
        self.assertIn("Salt did not answer", text)
        self.assertNotIn("secret words", text)
        self.assertNotIn(TOKEN, text)


class AsTheCommand(ReportCase):

    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        settings = self.base / "settings.json"
        settings.write_text(json.dumps({"tracking": {"clockify": {"mode": "auto"}, "salt": {"mode": "auto"},
                                                     "default": "Work", "board": BOARD}}), encoding="utf-8")
        env = {**os.environ, "WORKFLOW_AXA_HOME": str(self.base / "home"), "WORKFLOW_AXA_SETTINGS": str(settings),
               "WORKFLOW_AXA_HOOK_LOG": str(self.base / "hook.log"), "CLOCKIFY_API_KEY": KEY,
               "WORKFLOW_AXA_CLOCKIFY_URL": self.clockify.url, "WORKFLOW_AXA_SALT_URL": self.salt.url,
               "WORKFLOW_AXA_SALT_TOKEN": TOKEN}
        return subprocess.run([sys.executable, "-X", "utf8", "-I", str(ROOT / "hooks/tracker.py"), *args], input="",
                              capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)

    def test_the_command_prints_the_report_and_writes_nothing(self):
        today = datetime.now(timezone.utc).replace(microsecond=0)
        start = (today - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.clockify.entries = [entry(start, None)]
        done = self.run_cli("--report", "today")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("Clockify", done.stdout)
        for secret in (KEY, TOKEN, self.clockify.url, self.salt.url):
            self.assertNotIn(secret, done.stdout)
        self.assertEqual({r["method"] for r in self.clockify.requests}, {"GET"})
        self.assertFalse((self.base / "home" / "tracker").exists())

    def test_a_missing_or_unknown_day_is_a_usage_message(self):
        for args in (("--report",), ("--report", "tomorrow")):
            with self.subTest(args=args):
                done = self.run_cli(*args)
                self.assertEqual(done.returncode, 2)
                self.assertIn("today or yesterday", done.stdout)


if __name__ == "__main__":
    unittest.main()
