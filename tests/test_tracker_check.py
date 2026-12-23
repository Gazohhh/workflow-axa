"""T6 of docs/plans/2026-12-21-auto-time-and-task-logging: the read-only `tracker.py --check` and `--find-board`
(R2, A10). They report what is connected and what does not match, write nothing to Clockify or Salt, keep the state
folder untouched and never print a key, a token or an address."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_approval_hook import ROOT
from test_tracker_clockify import KEY
from test_tracker_process import FakeServer
from test_tracker_salt import BOARD, TOKEN, FakeSaltServer

HOOKS = str(ROOT / "hooks")
if HOOKS not in sys.path:
    sys.path.insert(0, HOOKS)

from tracker_lib import check  # noqa: E402
from tracker_lib.clockify import Budget, Clockify  # noqa: E402
from tracker_lib.config import Config  # noqa: E402
from tracker_lib.salt import Salt  # noqa: E402
from tracker_lib.state import Store  # noqa: E402


class CheckCase(unittest.TestCase):

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.clockify_server, self.salt_server = FakeServer(), FakeSaltServer()
        self.addCleanup(self.clockify_server.close)
        self.addCleanup(self.salt_server.close)

    def config(self, clockify="auto", salt="off", folder_map=None, default="Work", board=BOARD, key=KEY,
               token=TOKEN, salt_url=None, parallel="follow") -> Config:
        return Config(clockify, salt, parallel, {"kemwell": "Kemwell"} if folder_map is None else folder_map, default,
                      board, key, self.base / "state", self.clockify_server.url,
                      self.salt_server.url if salt_url is None else salt_url, token)

    def clients(self, config: Config):
        scratch = Store(self.base / "scratch")
        budget = Budget()
        clockify = Clockify(config.key, config.clockify_url, scratch, budget) \
            if config.clockify != "off" and config.key else None
        salt = Salt(config.salt_url, config.salt_token, scratch, budget) \
            if config.salt != "off" and config.salt_url and config.salt_token else None
        return clockify, salt

    def report(self, config: Config) -> tuple[str, bool]:
        lines, ok = check.report(config, *self.clients(config))
        return "\n".join(lines), ok


class WhatIsConnected(CheckCase):

    def test_nothing_connected_passes_and_calls_nothing(self):
        text, ok = self.report(self.config(clockify="off"))
        self.assertTrue(ok)
        self.assertIn("Clockify: off", text)
        self.assertIn("Salt: off", text)
        self.assertEqual((self.clockify_server.requests, self.salt_server.requests), ([], []))

    def test_only_clockify_connected_leaves_salt_off_and_untouched(self):
        text, ok = self.report(self.config())
        self.assertTrue(ok, text)
        self.assertIn("Clockify: auto", text)
        self.assertIn("CLOCKIFY_API_KEY is set", text)
        self.assertIn("Clockify answered: 2 project(s)", text)
        self.assertIn("map kemwell -> Kemwell: ok", text)
        self.assertIn("default Work: ok", text)
        self.assertIn("Salt: off", text)
        self.assertEqual(self.salt_server.requests, [])
        self.assertTrue(text.rstrip().endswith("Check passed."))

    def test_a_project_the_map_or_default_names_but_clockify_lacks_is_named(self):
        text, ok = self.report(self.config(folder_map={"kemwell": "Kemwell", "bkk": "BKK"}, default="Nope"))
        self.assertFalse(ok)
        self.assertIn("map bkk -> BKK: no such project in Clockify", text)
        self.assertIn("default Nope: no such project in Clockify", text)
        self.assertIn("Check found 2 problem(s).", text)

    def test_no_map_match_and_no_default_is_called_out(self):
        text, ok = self.report(self.config(folder_map={}, default=None))
        self.assertFalse(ok)
        self.assertIn("no project map and no default", text)

    def test_a_missing_key_is_a_problem_and_nothing_is_called(self):
        text, ok = self.report(self.config(key=""))
        self.assertFalse(ok)
        self.assertIn("CLOCKIFY_API_KEY is not set", text)
        self.assertEqual(self.clockify_server.requests, [])

    def test_a_clockify_that_does_not_answer_is_a_problem_without_the_key(self):
        self.clockify_server.mode = "error"
        text, ok = self.report(self.config())
        self.assertFalse(ok)
        self.assertIn("Clockify did not answer", text)
        self.assertNotIn(KEY, text)

    def test_the_parallel_setting_is_shown(self):
        self.assertIn("parallel: single", self.report(self.config(parallel="single"))[0])


class SaltPart(CheckCase):

    def test_a_matching_board_passes(self):
        text, ok = self.report(self.config(clockify="off", salt="ask"))
        self.assertTrue(ok, text)
        self.assertIn("Salt: ask", text)
        self.assertIn("WORKFLOW_AXA_SALT_URL is set", text)
        self.assertIn("WORKFLOW_AXA_SALT_TOKEN is set", text)
        self.assertIn("board: set", text)
        self.assertIn("Salt answered: the board has Status with In Progress and Done", text)
        self.assertEqual({name for name, _ in self.salt_server.tools()}, {"get_collection"})

    def test_a_board_without_the_options_is_a_problem(self):
        self.salt_server.schema = {"properties": [{"id": "p", "name": "Status", "options": [{"id": "x", "name": "Open"}]}]}
        text, ok = self.report(self.config(clockify="off", salt="auto"))
        self.assertFalse(ok)
        self.assertIn("Salt board problem", text)

    def test_missing_address_token_or_board_are_each_named_and_nothing_is_called(self):
        for given, expect in ((dict(salt_url=""), "WORKFLOW_AXA_SALT_URL is not set or is not an https address"),
                              (dict(token=""), "WORKFLOW_AXA_SALT_TOKEN is not set"),
                              (dict(board=None), "board: not set")):
            with self.subTest(expect=expect):
                text, ok = self.report(self.config(clockify="off", salt="auto", **given))
                self.assertFalse(ok)
                self.assertIn(expect, text)
        self.assertEqual(self.salt_server.requests, [])

    def test_a_refusing_salt_is_a_problem_without_the_token_or_what_salt_said(self):
        self.salt_server.mode = "tool_error"
        text, ok = self.report(self.config(clockify="off", salt="auto"))
        self.assertFalse(ok)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn("secret words", text)


class ReadOnly(CheckCase):

    def test_nothing_is_written_to_clockify_salt_or_the_state_folder(self):
        config = self.config(salt="auto")
        self.report(config)
        self.assertEqual({r["method"] for r in self.clockify_server.requests}, {"GET"})
        self.assertEqual({name for name, _ in self.salt_server.tools()}, {"get_collection"})
        self.assertFalse((self.base / "state").exists())

    def test_the_report_never_holds_a_key_a_token_or_an_address(self):
        text, _ = self.report(self.config(salt="auto"))
        for secret in (KEY, TOKEN, self.salt_server.url, self.clockify_server.url):
            self.assertNotIn(secret, text)


class FindingTheBoard(CheckCase):

    def test_the_search_lists_ids_and_titles_as_plain_data(self):
        self.salt_server.answer = lambda name, args: json.dumps({"results": [  # type: ignore[method-assign]
            {"id": "page-1", "title": "Tasks"}, {"id": "page-2", "title": "Old\x1b[31m tasks\nboard " + "x" * 200}]})
        _, salt = self.clients(self.config(clockify="off", salt="ask"))
        assert salt is not None
        lines = check.find_board(salt, "tasks")
        self.assertEqual(lines[0], "page-1  Tasks")
        self.assertNotIn("\x1b", lines[1])
        self.assertNotIn("\n", lines[1])
        self.assertLessEqual(len(lines[1]), 120)
        self.assertEqual(self.salt_server.tools()[0], ("search", {"query": "tasks"}))

    def test_no_match_says_so(self):
        self.salt_server.answer = lambda name, args: json.dumps({"results": []})  # type: ignore[method-assign]
        _, salt = self.clients(self.config(clockify="off", salt="ask"))
        assert salt is not None
        self.assertEqual(check.find_board(salt, "tasks"), ["Salt has no page that matches 'tasks'."])


class AsTheCommand(CheckCase):

    def run_check(self, *args: str, token: str = TOKEN) -> subprocess.CompletedProcess:
        settings = self.base / "settings.json"
        settings.write_text(json.dumps({"tracking": {"clockify": {"mode": "auto"}, "salt": {"mode": "ask"},
                                                     "map": {"kemwell": "Kemwell"}, "default": "Work", "board": BOARD}}),
                            encoding="utf-8")
        env = {**os.environ, "WORKFLOW_AXA_HOME": str(self.base / "home"), "WORKFLOW_AXA_SETTINGS": str(settings),
               "WORKFLOW_AXA_HOOK_LOG": str(self.base / "hook.log"), "CLOCKIFY_API_KEY": KEY,
               "WORKFLOW_AXA_CLOCKIFY_URL": self.clockify_server.url, "WORKFLOW_AXA_SALT_URL": self.salt_server.url,
               "WORKFLOW_AXA_SALT_TOKEN": token}
        return subprocess.run([sys.executable, "-X", "utf8", "-I", str(ROOT / "hooks/tracker.py"), *args], input="",
                              capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)

    def test_check_prints_the_report_exits_zero_when_it_matches_and_writes_no_state(self):
        done = self.run_check("--check")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("Check passed.", done.stdout)
        for secret in (KEY, TOKEN, self.salt_server.url, self.clockify_server.url):
            self.assertNotIn(secret, done.stdout)
        self.assertFalse((self.base / "home" / "tracker").exists())
        self.assertEqual({r["method"] for r in self.clockify_server.requests}, {"GET"})

    def test_check_exits_one_when_something_does_not_match(self):
        done = self.run_check("--check", token="")
        self.assertEqual(done.returncode, 1)
        self.assertIn("WORKFLOW_AXA_SALT_TOKEN is not set", done.stdout)

    def test_projects_lists_the_clockify_project_names(self):
        done = self.run_check("--projects")
        self.assertEqual((done.returncode, done.stdout.split()), (0, ["Kemwell", "Work"]))
        self.assertEqual({r["method"] for r in self.clockify_server.requests}, {"GET"})

    def test_find_board_prints_candidates(self):
        self.salt_server.answer = lambda name, args: json.dumps({"results": [{"id": "page-1", "title": "Tasks"}]})  # type: ignore[method-assign]
        done = self.run_check("--find-board", "tasks")
        self.assertEqual(done.returncode, 0)
        self.assertIn("page-1  Tasks", done.stdout)


if __name__ == "__main__":
    unittest.main()
