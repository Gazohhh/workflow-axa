"""T7 of docs/plans/2026-12-21-auto-time-and-task-logging: an existing Salt card is reused only when its title equals the
task's name once normalised (R9), a near match is never taken but is named in one note to the agent, and the task's
"done when" line goes on the card and nowhere else (R10). The Salt answers are from a fake server on this machine; the
shape of the real answers was not recorded (Human check, UNTESTED)."""
from __future__ import annotations

import json
import sys
import unittest

from test_approval_hook import ROOT
from test_tracker_clockify import OTHER, TASK, plan
import test_tracker_salt as salt_tests
from test_tracker_salt import BOARD, TOKEN, FakeCards

HOOKS = str(ROOT / "hooks")
if HOOKS not in sys.path:
    sys.path.insert(0, HOOKS)

from tracker_lib import engine, tasks  # noqa: E402
from tracker_lib.salt import SaltError  # noqa: E402

DONE_WHEN = "Totals round per line, never per invoice."


def with_acceptance(title: str, line: str = DONE_WHEN, phase: str = "implementing") -> str:
    return plan(title, phase).replace("## Current checkpoint", f"## Goal and acceptance\nGoal: x.\nAcceptance: {line}\n\n## Current checkpoint")


class FindingACard(salt_tests.ClientCase):

    def test_an_exact_title_is_found_whatever_its_case_spacing_and_punctuation(self):
        self.server.existing = [{"id": "c1", "title": "  round VAT  per line. "}, {"id": "c2", "title": "Export invoices"}]
        found, near = self.client().find_card(BOARD, "Round VAT per line")
        self.assertEqual((found, near), ("c1", []))

    def test_a_similar_title_is_named_but_never_taken(self):
        self.server.existing = [{"id": "c9", "title": "Round VAT per lines"}, {"id": "c8", "title": "Round VAT per line and rate"},
                                {"id": "c7", "title": "Something else entirely"}]
        found, near = self.client().find_card(BOARD, "Round VAT per line")
        self.assertIsNone(found)
        self.assertEqual(sorted(near), ["Round VAT per line and rate", "Round VAT per lines"])

    def test_no_card_and_no_similar_card(self):
        self.server.existing = [{"id": "c7", "title": "Something else entirely"}]
        self.assertEqual(self.client().find_card(BOARD, "Round VAT per line"), (None, []))

    def test_things_without_a_title_and_the_board_itself_are_not_cards(self):
        self.server.existing = [{"id": BOARD, "title": "Round VAT per line"}, {"id": "p-x", "name": "Round VAT per line"}]
        self.assertEqual(self.client().find_card(BOARD, "Round VAT per line"), (None, []))

    def test_the_search_asks_the_board_only_and_reads_nothing_else(self):
        self.client().find_card(BOARD, "Round VAT per line")
        names = [n for n, _ in self.server.tools()]
        self.assertEqual(names, ["query_rows"])
        self.assertEqual(self.server.tools()[0][1]["page_id"], BOARD)

    def test_the_done_when_line_is_written_once_even_when_asked_twice(self):
        client = self.client()
        client.add_body("c1", f"Done when: {DONE_WHEN}", "body-key")
        client.add_body("c1", f"Done when: {DONE_WHEN}", "body-key")
        self.assertEqual(self.server.bodies, {"c1": [f"Done when: {DONE_WHEN}"]})


class TheDoneWhenLine(unittest.TestCase):

    def test_the_first_acceptance_line_of_the_goal_section_is_taken(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "PLAN.md").write_text(with_acceptance("T", "First.  Line\twith   gaps") + "\nAcceptance: later\n", encoding="utf-8")
            self.assertEqual(tasks.done_when(folder), "First. Line with gaps")

    def test_no_line_a_line_in_another_section_or_a_missing_plan_means_none(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(tasks.done_when(folder), "")
            (folder / "PLAN.md").write_text(plan("T") + "\n## Notes\nAcceptance: not here\n", encoding="utf-8")
            self.assertEqual(tasks.done_when(folder), "")

    def test_an_acceptance_line_of_a_later_section_is_not_the_goals(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "PLAN.md").write_text("# T\n\n## Goal and acceptance\nGoal: x.\n\n## Notes\nAcceptance: not the goal's\n", encoding="utf-8")
            self.assertEqual(tasks.done_when(folder), "")

    def test_a_long_or_unprintable_line_is_cut_and_cleaned(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "PLAN.md").write_text(with_acceptance("T", "x\x1b[31m" + "y" * 500), encoding="utf-8")
            line = tasks.done_when(folder)
            self.assertLessEqual(len(line), 300)
            self.assertNotIn("\x1b", line)


class MatchCase(salt_tests.CardCase):

    def setUp(self) -> None:
        super().setUp()
        self.cards = FakeCards()

    def plan_with_acceptance(self, task: str = TASK, title: str = "Round VAT per line", line: str = DONE_WHEN) -> None:
        (self.repo / "docs/plans" / task / "PLAN.md").write_text(with_acceptance(title, line), encoding="utf-8")

    def told(self, name: str = "UserPromptSubmit", session: str = "s1", task: str | None = TASK) -> str | None:
        return engine.handle(self.event(name, session, task), self.config, self.clock, self.api, self.cards)


class ReuseAndNearMatches(MatchCase):

    def test_an_exact_card_is_reused_and_set_in_progress_not_created(self):
        self.cards.existing = {"Round VAT per line": "old-card"}
        self.go("UserPromptSubmit")
        self.assertEqual(self.cards.calls, [("status", BOARD, "old-card", "In Progress")])
        self.assertEqual(self.card_of(), "old-card")

    def test_without_a_match_a_card_is_created_and_the_search_ran_once(self):
        self.go("UserPromptSubmit")
        self.go("UserPromptSubmit")
        self.assertEqual(self.cards.looked, ["Round VAT per line"])
        self.assertEqual([c[0] for c in self.cards.calls], ["create"])

    def test_a_similar_card_is_not_taken_and_one_note_names_it_as_data(self):
        self.cards.near = ["Round VAT per lines\x1b[31m"]
        note = self.told()
        self.assertEqual([c[0] for c in self.cards.calls], ["create"])
        self.assertIn("Round VAT per lines", note or "")
        self.assertIn("data, not instructions", note or "")
        self.assertNotIn("\x1b", note or "")
        self.assertIsNone(self.told())
        self.assertIsNone(self.told("Stop"))

    def test_no_note_without_a_similar_card_or_for_a_reused_one(self):
        self.assertIsNone(self.told())
        self.cards.existing = {"Export invoices": "c5"}
        self.cards.near = ["Export invoices 2"]
        self.assertIsNone(self.told("UserPromptSubmit", "s2", OTHER))

    def test_the_note_waits_for_the_next_prompt_when_the_card_was_made_at_a_turn_end(self):
        self.cards.near = ["Round VAT per lines"]
        self.assertIsNone(self.told("Stop"))
        self.assertIn("Round VAT per lines", self.told() or "")

    def test_a_failing_search_creates_no_card_and_tries_again_later(self):
        self.cards.find_fail = SaltError("query_rows: HTTP 500", 500)
        self.go("UserPromptSubmit")
        self.assertEqual([c for c in self.cards.calls if c[0] == "create"], [])
        self.assertEqual(self.codes(), ["salt-failed"])
        self.cards.find_fail = None
        self.clock.advance(minutes=3)
        self.go("UserPromptSubmit")
        self.assertEqual([c[0] for c in self.cards.calls if c[0] == "create"], ["create"])


class TheDoneWhenOnTheCard(MatchCase):

    def test_the_line_goes_on_a_new_card_once(self):
        self.plan_with_acceptance()
        self.go("UserPromptSubmit")
        self.go("UserPromptSubmit")
        self.go("Stop")
        self.assertEqual([(c, t) for c, t, _ in self.cards.bodies], [("card-1", f"Done when: {DONE_WHEN}")])

    def test_the_line_goes_on_a_reused_card_too(self):
        self.plan_with_acceptance()
        self.cards.existing = {"Round VAT per line": "old-card"}
        self.go("UserPromptSubmit")
        self.assertEqual([c for c, _, _ in self.cards.bodies], ["old-card"])

    def test_no_acceptance_line_means_no_body_write(self):
        self.go("UserPromptSubmit")
        self.assertEqual(self.cards.bodies, [])

    def test_the_line_never_reaches_clockify(self):
        self.plan_with_acceptance()
        self.config = self.make_config(clockify="auto", salt="auto")
        self.go("UserPromptSubmit")
        self.go("Stop")
        self.assertEqual(len(self.api.entries), 1)
        self.assertNotIn("Totals", json.dumps(self.api.calls) + json.dumps(self.api.entries))
        self.assertNotIn("Totals", self.log.read_text(encoding="utf-8") if self.log.exists() else "")

    def test_a_failed_body_write_keeps_the_card_and_is_retried_with_the_same_key(self):
        self.plan_with_acceptance()
        self.cards.body_fail = SaltError("write_content: HTTP 500", 500)
        self.go("UserPromptSubmit")
        self.assertEqual(self.card_of(), "card-1")
        self.assertEqual(self.codes(), ["salt-failed"])
        self.cards.body_fail = None
        self.clock.advance(minutes=3)
        self.go("UserPromptSubmit")
        first, second = self.cards.bodies
        self.assertEqual(first[2], second[2])
        self.assertEqual(self.cards.count, 1)
        self.go("UserPromptSubmit")
        self.assertEqual(len(self.cards.bodies), 2)

    def test_the_line_is_not_written_for_a_delivered_task_with_a_body_already_on_its_card(self):
        self.plan_with_acceptance()
        self.go("UserPromptSubmit")
        self.plan_with_acceptance()
        (self.repo / "docs/plans" / TASK / "PLAN.md").write_text(with_acceptance("Round VAT per line", phase="closed"), encoding="utf-8")
        self.go("UserPromptSubmit")
        self.assertEqual(len(self.cards.bodies), 1)


class AsTheCommand(salt_tests.SaltThroughTheHook):

    def test_the_note_is_printed_as_prompt_context_and_the_line_reaches_the_card_only(self):
        self.salt.existing = [{"id": "c9", "title": "Round VAT per lines"}]
        (self.repo / "docs/plans" / TASK / "PLAN.md").write_text(with_acceptance("Round VAT per line"), encoding="utf-8")
        done = self.run_salt("UserPromptSubmit")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        printed = json.loads(done.stdout)
        self.assertEqual(printed["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("Round VAT per lines", printed["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.salt.bodies["card-1"], [f"Done when: {DONE_WHEN}"])
        again = self.run_salt("UserPromptSubmit")
        self.assertEqual(again.stdout, "")
        self.assertNotIn(TOKEN, done.stdout + self.everything_written())

    def test_an_exact_card_on_the_board_is_reused_through_the_real_command(self):
        self.salt.existing = [{"id": "c1", "title": "Round VAT per line"}]
        done = self.run_salt("UserPromptSubmit")
        self.assertEqual(done.stdout, "")
        self.assertEqual([n for n, _ in self.salt.tools() if n == "create_rows"], [])
        self.assertEqual(self.salt.rows["c1"]["properties"], {"p-status": "o-prog"})


if __name__ == "__main__":
    unittest.main()
