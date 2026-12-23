"""T4 of docs/plans/2026-12-21-auto-time-and-task-logging: Clockify single mode (R14 single, A7) and sessions with no
task (R13, A9). In single mode one timer names every task that is active at once. A session with no task is logged by
its folder: at once in auto mode, after the owner's Yes in ask mode, and that Yes is read from the conversation each
time, never kept in the state file."""
from __future__ import annotations

import json
import sys
import unittest

from test_approval_hook import ROOT, Rows
from test_tracker_clockify import KEY, OTHER, TASK, EngineCase, plan
from test_tracker_process import HookProcessCase

HOOKS = str(ROOT / "hooks")
if HOOKS not in sys.path:
    sys.path.insert(0, HOOKS)

from tracker_lib import approval_link, engine  # noqa: E402
from tracker_lib.config import Config  # noqa: E402

VAT, EXPORT = "Round VAT per line", "Export invoices"
BOTH = f"workflow: {VAT}, {EXPORT}"


class ModesCase(EngineCase):
    parallel = "follow"

    def make_config(self, clockify: str = "auto", salt: str = "off", **extra) -> Config:
        return Config(clockify, salt, extra.get("parallel", self.parallel), {"kemwell": "Kemwell"}, "Work", None, KEY,
                      self.folder, "http://127.0.0.1:9")

    def set_phase(self, phase: str, task: str = TASK) -> None:
        title = VAT if task == TASK else EXPORT
        (self.repo / "docs/plans" / task / "PLAN.md").write_text(plan(title, phase), encoding="utf-8")

    def descriptions(self) -> list[str]:
        return [e["description"] for e in self.api.entries]


class SingleMode(ModesCase):
    parallel = "single"

    def two_tasks(self) -> None:
        self.fire("UserPromptSubmit", "s1", TASK)
        self.clock.advance(minutes=2)
        self.fire("UserPromptSubmit", "s2", OTHER)

    def test_two_tasks_at_once_share_one_timer_that_names_both(self):
        self.two_tasks()
        self.assertEqual(len(self.api.entries), 1)
        self.assertEqual(self.descriptions(), [BOTH])
        self.assertEqual(self.api.entries[0]["timeInterval"]["start"], "2026-12-21T10:00:00Z")
        self.assertEqual(self.api.network().count("stop"), 0)

    def test_a_single_task_is_still_described_with_its_name(self):
        self.fire("UserPromptSubmit", "s1", TASK)
        self.assertEqual(self.descriptions(), [f"workflow: {VAT}"])

    def test_going_back_to_a_task_already_named_changes_nothing_and_costs_one_call(self):
        self.two_tasks()
        self.api.calls.clear()
        self.clock.advance(minutes=2)
        self.fire("UserPromptSubmit", "s1", TASK)
        self.assertEqual(self.api.network(), ["running"])
        self.assertEqual(self.descriptions(), [BOTH])

    def test_a_turn_end_of_either_task_keeps_the_timer_and_makes_no_call(self):
        self.two_tasks()
        self.api.calls.clear()
        self.clock.advance(minutes=3)
        self.fire("Stop", "s2", OTHER)
        self.assertEqual(self.state()["entry"]["last"], "2026-12-21T10:05:00Z")
        self.clock.advance(minutes=1)
        self.fire("Stop", "s1", TASK)
        self.assertEqual(self.api.network(), [])
        self.assertEqual(self.state()["entry"]["last"], "2026-12-21T10:06:00Z")

    def test_a_task_that_ends_leaves_the_others_on_the_same_timer_with_their_names(self):
        self.two_tasks()
        self.clock.advance(minutes=2)
        self.set_phase("closed", OTHER)
        self.fire("UserPromptSubmit", "s2", OTHER)
        self.assertEqual(self.descriptions(), [f"workflow: {VAT}"])
        self.assertNotIn("end", self.api.entries[0]["timeInterval"])

    def test_the_last_task_that_ends_stops_the_timer(self):
        self.two_tasks()
        self.clock.advance(minutes=2)
        self.set_phase("closed", OTHER)
        self.set_phase("paused", TASK)
        self.fire("UserPromptSubmit", "s2", OTHER)
        self.assertNotIn("end", self.api.entries[0]["timeInterval"])
        self.fire("UserPromptSubmit", "s1", TASK)
        self.assertEqual(self.api.entries[0]["timeInterval"]["end"], "2026-12-21T10:04:00Z")
        self.assertIsNone(self.state()["entry"])

    def test_a_task_idle_for_more_than_twenty_minutes_drops_off_the_name(self):
        self.two_tasks()
        for _ in range(3):
            self.clock.advance(minutes=10)
            self.fire("UserPromptSubmit", "s1", TASK)
        self.assertEqual(self.descriptions(), [f"workflow: {VAT}"])
        self.assertEqual(len(self.api.entries), 1)

    def test_the_description_is_renamed_only_when_it_changes(self):
        self.two_tasks()
        renames = [c for c in self.api.calls if c[0] == "rename"]
        self.assertEqual([c[2] for c in renames], [BOTH])

    def test_a_timer_stopped_by_hand_is_not_restarted_for_any_named_task(self):
        self.two_tasks()
        self.api.entries[0]["timeInterval"]["end"] = "2026-12-21T10:03:00Z"
        self.clock.advance(minutes=1)
        self.fire("UserPromptSubmit", "s1", TASK)
        self.clock.advance(minutes=1)
        self.fire("UserPromptSubmit", "s2", OTHER)
        self.assertEqual(len(self.api.entries), 1)
        self.assertEqual(self.api.network().count("start"), 1)

    def test_follow_mode_still_stops_the_first_entry_when_the_second_task_starts(self):
        self.config = self.make_config(parallel="follow")
        self.two_tasks()
        self.assertEqual(len(self.api.entries), 2)
        self.assertEqual(self.descriptions(), [VAT, EXPORT])

    def test_the_description_is_cut_to_300_characters(self):
        names = [f"Task number {n} " + "x" * 90 for n in range(6)]
        text = engine.describe(names)
        self.assertEqual(len(text), 300)
        self.assertTrue(text.startswith("workflow: Task number 0"))


class FolderSessionsInAutoMode(ModesCase):

    def test_a_session_with_no_task_is_logged_by_its_folder_from_the_first_prompt(self):
        self.fire("UserPromptSubmit", task=None)
        self.assertEqual(self.api.calls, [])
        self.clock.advance(minutes=3)
        self.fire("Stop", task=None)
        entry = self.api.entries[0]
        self.assertEqual((entry["description"], entry["projectId"]), ("kemwell-shop", "p-kemwell"))
        self.assertEqual(entry["timeInterval"]["start"], "2026-12-21T10:00:00Z")
        self.assertEqual(len(self.api.entries), 1)

    def test_later_events_of_that_session_keep_the_one_timer_and_cost_one_call(self):
        self.fire("UserPromptSubmit", task=None)
        self.clock.advance(minutes=3)
        self.fire("Stop", task=None)
        self.api.calls.clear()
        self.clock.advance(minutes=3)
        self.fire("UserPromptSubmit", task=None)
        self.fire("Stop", task=None)
        self.assertEqual(self.api.network(), ["running"])
        self.assertEqual(len(self.api.entries), 1)

    def test_the_default_project_is_used_for_a_folder_no_keyword_matches(self):
        elsewhere = self.base / "notes"
        elsewhere.mkdir()
        self.fire("UserPromptSubmit", task=None, cwd=elsewhere)
        self.clock.advance(minutes=1)
        self.fire("Stop", task=None, cwd=elsewhere)
        self.assertEqual((self.api.entries[0]["projectId"], self.api.entries[0]["description"]), ("p-work", "notes"))

    def test_a_session_that_names_a_task_folder_is_not_a_folder_session(self):
        self.fire("UserPromptSubmit", task=None)
        self.rows["s1"].say(f"Reading docs/plans/{TASK}/PLAN.md first.")
        self.clock.advance(minutes=1)
        self.fire("Stop", task=None)
        self.assertEqual(self.api.calls, [])

    def test_when_the_task_becomes_known_the_folder_timer_gives_way_to_the_task_timer(self):
        self.fire("UserPromptSubmit", task=None)
        self.clock.advance(minutes=3)
        self.fire("Stop", task=None)
        self.clock.advance(minutes=2)
        self.fire("UserPromptSubmit", task=TASK)
        first, second = self.api.entries
        self.assertEqual(first["timeInterval"]["end"], "2026-12-21T10:05:00Z")
        self.assertEqual(second["description"], VAT)
        self.assertNotIn("end", second["timeInterval"])

    def test_the_folder_session_ends_with_its_session(self):
        self.fire("UserPromptSubmit", task=None)
        self.clock.advance(minutes=2)
        self.fire("Stop", task=None)
        self.clock.advance(minutes=1)
        self.fire("SessionEnd", task=None)
        self.assertEqual(self.api.entries[0]["timeInterval"]["end"], "2026-12-21T10:03:00Z")

    def test_a_transcript_that_cannot_be_read_counts_as_naming_a_task_folder(self):
        self.assertTrue(approval_link.names_task_folder(str(self.base / "missing.jsonl"), str(self.repo)))

    def test_nothing_connected_for_clockify_means_no_folder_logging(self):
        self.config = self.make_config(clockify="off", salt="ask")
        self.fire("UserPromptSubmit", task=None)
        self.fire("Stop", task=None)
        self.assertEqual(self.api.calls, [])


class FolderSessionsInAskMode(ModesCase):
    QUESTION = "Log this session to Clockify by folder?"

    def setUp(self) -> None:
        super().setUp()
        self.config = self.make_config(clockify="ask")

    def stop(self, **extra) -> str | None:
        event = self.event("Stop", task=None, **extra)
        return engine.handle(event, self.config, self.clock, self.api)

    def first_turn(self) -> str | None:
        self.fire("UserPromptSubmit", task=None)
        self.clock.advance(minutes=3)
        return self.stop()

    def answer(self, value: str, question: str | None = None) -> None:
        rows = self.rows["s1"]
        rows.answer(rows.ask(question or self.QUESTION, ["Yes", "No"]), question or self.QUESTION, value)

    def test_the_first_turn_end_returns_one_fixed_note_that_names_the_question(self):
        note = self.first_turn()
        self.assertEqual(note, engine.FOLDER_NOTE)
        self.assertIn(self.QUESTION, note)
        self.assertEqual(self.api.calls, [])

    def test_the_note_is_given_once_per_session(self):
        self.first_turn()
        self.clock.advance(minutes=1)
        self.assertIsNone(self.stop())
        self.fire("UserPromptSubmit", task=None)
        self.assertIsNone(self.stop())

    def test_no_note_when_the_agent_is_already_continuing_from_a_stop_hook(self):
        self.fire("UserPromptSubmit", task=None)
        self.clock.advance(minutes=1)
        self.assertIsNone(self.stop(stop_hook_active=True))

    def test_a_prompt_event_never_returns_a_note(self):
        self.assertIsNone(engine.handle(self.event("UserPromptSubmit", task=None), self.config, self.clock, self.api))

    def test_yes_logs_the_session_from_its_first_prompt(self):
        self.first_turn()
        self.clock.advance(minutes=1)
        self.answer("Yes")
        self.clock.advance(minutes=1)
        self.assertIsNone(self.stop(stop_hook_active=True))
        entry = self.api.entries[0]
        self.assertEqual((entry["description"], entry["timeInterval"]["start"]), ("kemwell-shop", "2026-12-21T10:00:00Z"))

    def test_the_yes_is_noticed_at_the_next_prompt_too(self):
        self.first_turn()
        self.answer("Yes")
        self.clock.advance(minutes=2)
        self.fire("UserPromptSubmit", task=None)
        self.assertEqual(len(self.api.entries), 1)

    def test_no_writes_nothing_and_is_not_asked_again(self):
        self.first_turn()
        self.answer("No")
        for _ in range(3):
            self.clock.advance(minutes=2)
            self.fire("UserPromptSubmit", task=None)
            self.assertIsNone(self.stop())
        self.assertEqual(self.api.calls, [])

    def test_words_the_agent_or_owner_type_are_not_the_answer(self):
        self.first_turn()
        rows = self.rows["s1"]
        rows.say(self.QUESTION)
        rows.owner("yes")
        rows.say("Yes, log it")
        self.clock.advance(minutes=2)
        self.fire("UserPromptSubmit", task=None)
        self.assertEqual(self.api.calls, [])

    def test_an_answer_to_a_different_question_is_not_the_answer(self):
        self.first_turn()
        self.answer("Yes", "Log this session to Salt by folder?")
        self.fire("UserPromptSubmit", task=None)
        self.assertEqual(self.api.calls, [])

    def test_a_forged_state_file_cannot_give_the_consent(self):
        self.first_turn()
        data = self.state()
        for sess in data["sessions"].values():
            sess.update(consent=True, approved=True, answer="yes", asked=True)
        for record in data["tasks"].values():
            record.update(consent=True, approved=True)
        (self.folder / "state.json").write_text(json.dumps(data), encoding="utf-8")
        self.clock.advance(minutes=2)
        self.fire("UserPromptSubmit", task=None)
        self.assertEqual(self.api.calls, [])

    def test_a_session_that_names_a_task_folder_is_not_asked(self):
        self.fire("UserPromptSubmit", task=None)
        self.rows["s1"].owner(f"look at docs/plans/{TASK}")
        self.clock.advance(minutes=1)
        self.assertIsNone(self.stop())

    def test_a_task_in_ask_mode_is_not_a_folder_session_and_is_not_asked(self):
        self.fire("UserPromptSubmit", task=TASK)
        self.clock.advance(minutes=1)
        self.assertIsNone(engine.handle(self.event("Stop", task=TASK), self.config, self.clock, self.api))
        self.assertEqual(self.api.calls, [])


class StopNoteAsHostOutput(HookProcessCase):
    """The hook prints nothing at all, except the one fixed note, as the host's JSON, at a turn end."""

    def setUp(self) -> None:
        super().setUp()
        self.connect("ask")
        rows = Rows().router()
        rows.write(self.transcript)

    def event(self, name: str, **extra) -> dict:
        return {"hook_event_name": name, "session_id": "s9", "cwd": str(self.repo),
                "transcript_path": str(self.transcript), **extra}

    def test_the_first_turn_end_prints_one_block_decision_with_the_note_and_nothing_goes_to_clockify(self):
        quiet = self.run_hook("UserPromptSubmit", self.event("UserPromptSubmit"))
        self.assertEqual((quiet.returncode, quiet.stdout, quiet.stderr), (0, "", ""))
        done = self.run_hook("Stop", self.event("Stop"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        printed = json.loads(done.stdout)
        self.assertEqual(printed, {"decision": "block", "reason": engine.FOLDER_NOTE})
        self.assertEqual(self.server.calls("POST"), [])
        again = self.run_hook("Stop", self.event("Stop"))
        self.assertEqual(again.stdout, "")

    def test_a_continuing_stop_prints_nothing(self):
        done = self.run_hook("Stop", self.event("Stop", stop_hook_active=True))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_auto_mode_prints_nothing_at_a_turn_end(self):
        self.connect("auto")
        self.run_hook("UserPromptSubmit", self.event("UserPromptSubmit"))
        done = self.run_hook("Stop", self.event("Stop"))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(len(self.server.calls("POST")), 1)


if __name__ == "__main__":
    unittest.main()
