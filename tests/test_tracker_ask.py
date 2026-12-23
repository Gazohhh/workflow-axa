"""T3 of docs/plans/2026-12-21-auto-time-and-task-logging: ask mode (R5, A3). A service in ask mode writes nothing until
an approved offer of the session's own task lists the operation `track clockify`. The approval is the approval hook's
own (`validated`), reached through tracker_lib/approval_link.py; it is never copied."""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from test_approval_hook import OFFER, ROOT, TASK, ApprovalHookCase, Rows, offers
from test_tracker_clockify import KEY, Clock, FakeClockify
from test_tracker_process import FakeServer

HOOKS = str(ROOT / "hooks")
if HOOKS not in sys.path:
    sys.path.insert(0, HOOKS)

from lib import state as hook_state  # noqa: E402
from tracker_lib import approval_link, engine  # noqa: E402
from tracker_lib.config import Config  # noqa: E402

TRACK = {**OFFER, "operations": ["git commit", "track clockify"]}


class AskCase(ApprovalHookCase):

    def setUp(self) -> None:
        super().setUp()
        patched = mock.patch.dict(os.environ, {"WORKFLOW_AXA_HOOK_LOG": str(self.base / "hook.log"),
                                               "WORKFLOW_AXA_HOME": str(self.base / "home")})
        patched.start()
        self.addCleanup(patched.stop)
        saved = hook_state.CACHE_DIR
        hook_state.CACHE_DIR = self.base / "gate-cache"
        self.addCleanup(setattr, hook_state, "CACHE_DIR", saved)
        self.clock, self.api = Clock(), FakeClockify()
        self.config = Config("ask", "off", "follow", {}, "Work", None, KEY, self.base / "home" / "tracker",
                             "http://127.0.0.1:9")
        self.rows = Rows().router()
        self.rows.owner(f"pick up docs/plans/{TASK}")

    def fire(self, name: str = "UserPromptSubmit", rows: Rows | None = None) -> None:
        (rows or self.rows).write(self.path)
        event = {"hook_event_name": name, "session_id": "s-now", "cwd": str(self.repo),
                 "transcript_path": str(self.path)}
        engine.handle(event, self.config, self.clock, self.api)

    def tracking_offer(self, operations=None) -> dict:
        data = {**TRACK, "operations": operations or TRACK["operations"]}
        return offers.revise(self.folder, self.offer["id"], data)

    def present_and_answer(self, offer: dict, answer: str = "yes") -> None:
        self.presented(self.rows, offer=offers.load(self.folder, offer["id"]))
        if answer:
            self.rows.owner(answer)

    def timers(self) -> list[dict]:
        return self.api.entries


class BeforeApproval(AskCase):

    def test_with_no_offer_naming_the_operation_nothing_is_written(self):
        self.fire()
        self.clock.advance(minutes=3)
        self.fire("Stop")
        self.assertEqual(self.api.calls, [])

    def test_an_offer_that_is_shown_but_not_answered_writes_nothing(self):
        offer = self.tracking_offer()
        self.presented(self.rows, offer=offers.load(self.folder, offer["id"]))
        self.fire()
        self.assertEqual(self.api.calls, [])

    def test_the_offer_is_accepted_with_the_tracking_operation_names(self):
        made = offers.create(self.folder, {**OFFER, "operations": ["track clockify", "track salt"]})
        self.assertEqual(made["canonical"]["operations"], ["track clockify", "track salt"])

    def test_a_rejected_offer_writes_nothing(self):
        offer = self.tracking_offer()
        self.present_and_answer(offer, "no, change it")
        self.fire()
        self.assertEqual(self.api.calls, [])

    def test_an_agent_cannot_approve_its_own_offer(self):
        offer = self.tracking_offer()
        self.presented(self.rows, offer=offers.load(self.folder, offer["id"]))
        self.rows.say("Approve from this summary")
        self.rows.say("yes")
        self.fire()
        self.assertEqual(self.api.calls, [])

    def test_an_approved_offer_of_another_task_does_not_count(self):
        other = self.repo / "docs/plans" / "2026-12-01-other"
        other.mkdir()
        (other / "PLAN.md").write_text("# Other\n", encoding="utf-8")
        elsewhere = offers.create(other, {**TRACK})
        self.rows.say("Here is the offer.\n\n" + offers.presentation(offers.load(other, elsewhere["id"]), other))
        self.rows.owner("yes")
        self.rows.owner(f"pick up docs/plans/{TASK}")
        self.fire()
        self.assertEqual(self.api.calls, [])

    def test_a_task_with_no_offers_folder_or_a_damaged_offer_file_writes_nothing(self):
        offer = self.tracking_offer()
        self.present_and_answer(offer)
        path = self.folder / "offers" / f"offer-{offer['id']}.json"
        path.write_text("{ broken", encoding="utf-8")
        self.fire()
        self.assertEqual(self.api.calls, [])
        import shutil
        shutil.rmtree(self.folder / "offers")
        self.fire()
        self.assertEqual(self.api.calls, [])


class AfterApproval(AskCase):

    def approve(self) -> dict:
        offer = self.tracking_offer()
        self.present_and_answer(offer)
        return offer

    def test_after_approval_the_earlier_time_is_written_starting_at_the_first_prompt(self):
        self.fire()
        self.clock.advance(minutes=3)
        self.fire("Stop")
        self.assertEqual(self.api.calls, [])
        self.clock.advance(minutes=2)
        self.approve()
        self.clock.advance(minutes=1)
        self.fire()
        entry = self.timers()[0]
        self.assertEqual((entry["timeInterval"]["start"], entry["description"]), ("2026-12-21T10:00:00Z", "VAT"))
        self.assertNotIn("end", entry["timeInterval"])
        self.assertEqual(len(self.timers()), 1)

    def test_an_approval_is_noticed_at_the_next_turn_end_too(self):
        self.fire()
        self.clock.advance(minutes=4)
        self.approve()
        self.fire("Stop")
        self.assertEqual(self.timers()[0]["timeInterval"]["start"], "2026-12-21T10:00:00Z")

    def test_idle_hours_before_the_approval_are_not_written(self):
        self.fire()
        self.clock.advance(hours=3)
        self.fire()
        self.clock.advance(minutes=2)
        self.approve()
        self.fire("Stop")
        closed, running = self.timers()
        self.assertEqual((closed["timeInterval"]["start"], closed["timeInterval"]["end"]),
                         ("2026-12-21T10:00:00Z", "2026-12-21T10:05:00Z"))
        self.assertEqual(running["timeInterval"]["start"], "2026-12-21T13:00:00Z")

    def test_later_prompts_after_the_first_write_cost_one_call_and_add_nothing(self):
        self.fire()
        self.approve()
        self.clock.advance(minutes=1)
        self.fire()
        self.api.calls.clear()
        self.clock.advance(minutes=2)
        self.fire()
        self.assertEqual(self.api.network(), ["running"])
        self.assertEqual(len(self.timers()), 1)

    def test_a_revoked_offer_writes_nothing_more(self):
        self.fire()
        offer = self.approve()
        offers.revoke(self.folder, offer["id"])
        self.fire()
        self.assertEqual(self.api.calls, [])

    def test_an_offer_superseded_by_one_without_the_operation_writes_nothing_more(self):
        self.fire()
        offer = self.approve()
        newer = offers.revise(self.folder, offer["id"], {**TRACK, "operations": ["git commit"]})
        self.presented(self.rows, offer=offers.load(self.folder, newer["id"]))
        self.rows.owner("yes")
        self.fire()
        self.assertEqual(self.api.calls, [])

    def test_the_hooks_own_decision_is_unchanged_by_the_check(self):
        """validated() may record the decision reference in the offer file; that must not break the offer."""
        self.fire()
        offer = self.approve()
        self.fire()
        saved = json.loads((self.folder / "offers" / f"offer-{offer['id']}.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["state"], "approved")
        self.assertTrue(saved["decision"]["session"])
        events = load_hook_events(self)
        self.assertTrue(load_hook_module(self).validated(self.folder, offers.load(self.folder, offer["id"]), self.path,
                                                         events)[0])
        self.assertEqual(approval_link.approved(TASK, self.repo, str(self.path), "track clockify")[0], True)

    def test_the_check_runs_once_per_event_and_only_when_an_offer_names_the_operation(self):
        approval = load_hook_module(self)
        with mock.patch.object(approval, "validated", wraps=approval.validated) as spy, \
                mock.patch.dict(sys.modules, {"approval": approval}):
            self.fire()
            self.assertEqual(spy.call_count, 0)
            offer = self.approve()
            self.fire("Stop")
            self.assertEqual(spy.call_count, 1)
            self.assertTrue(offers.load(self.folder, offer["id"])["canonical"])

    def test_auto_mode_does_not_need_an_offer(self):
        self.config = Config("auto", "off", "follow", {}, "Work", None, KEY, self.base / "home" / "tracker",
                             "http://127.0.0.1:9")
        self.fire()
        self.assertEqual(self.api.network(), ["running", "start"])


def load_hook_module(case: AskCase):
    import approval
    return approval


def load_hook_events(case: AskCase):
    import approval
    return approval.read_events(case.path, case.repo)


class AskModeAsTheHostStartsIt(AskCase):
    """The real hook command, an approved offer in the transcript and a fake Clockify server."""

    def run_hook(self, name: str = "UserPromptSubmit"):
        import shlex
        import subprocess
        from test_tracker_process import registered
        command = registered(name)[0]["command"].replace("${CLAUDE_PLUGIN_ROOT}", ROOT.as_posix())
        self.rows.write(self.path)
        settings = self.base / "tracking.json"
        settings.write_text(json.dumps({"tracking": {"clockify": {"mode": "ask"}, "default": "Work"}}),
                            encoding="utf-8")
        env = {**os.environ, "WORKFLOW_AXA_SETTINGS": str(settings), "CLOCKIFY_API_KEY": KEY,
               "WORKFLOW_AXA_CLOCKIFY_URL": self.server.url, "WORKFLOW_AXA_GATE_CACHE": str(self.base / "gate")}
        payload = json.dumps({"hook_event_name": name, "session_id": "s-now", "cwd": str(self.repo),
                              "transcript_path": str(self.path)})
        return subprocess.run(shlex.split(command), input=payload, capture_output=True, text=True, encoding="utf-8",
                              env=env, timeout=60)

    def test_nothing_is_sent_before_the_approval_and_the_entry_follows_it(self):
        self.server = FakeServer()
        self.addCleanup(self.server.close)
        done = self.run_hook()
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.server.requests, [])
        self.present_and_answer(self.tracking_offer())
        done = self.run_hook("Stop")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(len(self.server.calls("POST")), 1)
        self.assertEqual(self.server.calls("POST")[0]["body"]["description"], "VAT")


class TheSpecifySkillNamesTheOperations(unittest.TestCase):

    def test_workflow_specify_lists_the_tracking_operations_for_connected_services(self):
        text = (ROOT / "skills/workflow-specify/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("`track clockify`", text)
        self.assertIn("`track salt`", text)
        self.assertIn("ask mode", text)


if __name__ == "__main__":
    unittest.main()
