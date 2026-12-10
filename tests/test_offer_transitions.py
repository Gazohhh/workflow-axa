"""The offer lifecycle table in skills/workflow/scripts/offers.py (STATES, TRANSITIONS; contract C-OFFER-1): every
(state, event) pair, checked against an expected matrix written here independently, both through the table and
through the record functions that change an offer's state; the record checks on load; and the state list of
C-OFFER-1 in docs/RULE-CONTRACTS.md compared with STATES."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("workflow_axa_offers_transitions", ROOT / "skills/workflow/scripts/offers.py")
offers = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = offers
spec.loader.exec_module(offers)

BASE = {"behaviour": "Round VAT per line", "paths": ["src/vat.ts"], "operations": ["git commit"]}
STATES = ("draft", "approved", "superseded", "revoked")
EVENTS = ("approve", "reapprove", "supersede", "revoke", "decide_presentation")
# The expected lifecycle, written independently of offers.TRANSITIONS: state -> event -> state after, or None (refused).
EXPECTED = {
    "draft": {"approve": "approved", "reapprove": None, "supersede": "superseded", "revoke": "revoked",
              "decide_presentation": "draft"},
    "approved": {"approve": None, "reapprove": "approved", "supersede": "superseded", "revoke": "revoked",
                 "decide_presentation": "approved"},
    "superseded": {event: None for event in EVENTS},
    "revoked": {event: None for event in EVENTS},
}


class TransitionTable(unittest.TestCase):

    def test_the_table_names_exactly_the_expected_states_and_events(self):
        self.assertEqual(tuple(offers.STATES), STATES)
        self.assertEqual(set(offers.TRANSITIONS), set(EVENTS))
        self.assertEqual(offers.INITIAL_STATE, "draft")
        for event, (allowed, after, message) in offers.TRANSITIONS.items():
            self.assertTrue(set(allowed) <= set(STATES), event)
            self.assertIn(after, STATES + (None,), event)
            self.assertIn("{id}", message, event)

    def test_every_state_and_event_pair_matches_the_expected_matrix(self):
        for state in STATES:
            for event in EVENTS:
                with self.subTest(state=state, event=event):
                    want = EXPECTED[state][event]
                    if want is None:
                        with self.assertRaises(offers.OfferError):
                            offers.next_state(state, event)
                    else:
                        self.assertEqual(offers.next_state(state, event), want)

    def test_nothing_leaves_a_terminal_state(self):
        for state in ("superseded", "revoked"):
            self.assertFalse(any(state in allowed for allowed, _, _ in offers.TRANSITIONS.values()), state)

    def test_unknown_events_and_states_are_programming_errors(self):
        with self.assertRaises(ValueError):
            offers.next_state("draft", "approve-twice")
        with self.assertRaises(ValueError):
            offers.next_state("pending", "approve")

    def test_a_refused_transition_changes_nothing(self):
        offer = {"id": 3, "state": "revoked", "decision": None}
        with self.assertRaisesRegex(offers.OfferError, r"offer #3 is already revoked"):
            offers.transition(offer, "revoke", decision={"x": 1})
        self.assertEqual(offer, {"id": 3, "state": "revoked", "decision": None})


class RecordFunctionsFollowTheTable(unittest.TestCase):
    """Each record function on an offer in each state: allowed pairs reach EXPECTED's state, refused ones raise and
    leave the file unchanged."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.task = Path(tmp.name) / "docs/plans/2026-12-10-vat"
        self.task.mkdir(parents=True)

    def offer_in(self, state: str) -> int:
        offer = offers.create(self.task, {**BASE, "display": state})
        if state == "approved":
            offers.approve(self.task, offer["id"], "s1", "t1", "p1")
        elif state == "superseded":
            offers.revise(self.task, offer["id"], {**BASE, "paths": ["src/vat.ts", "src/other.ts"]})
        elif state == "revoked":
            offers.revoke(self.task, offer["id"])
        self.assertEqual(offers.load(self.task, offer["id"])["state"], state)
        return offer["id"]

    def run_event(self, event: str, offer_id: int):
        if event == "approve":
            return offers.approve(self.task, offer_id, "s2", "t2", "p2")
        if event == "reapprove":
            return offers.reapprove(self.task, offer_id, "s2", "t2", "p2")
        if event == "supersede":
            return offers.revise(self.task, offer_id, {**BASE, "paths": ["src/vat.ts", f"src/{offer_id}.ts"]})
        if event == "revoke":
            return offers.revoke(self.task, offer_id)
        return offers.set_presentation(self.task, offer_id, "chat")

    def test_every_pair_through_the_record_functions(self):
        for state in STATES:
            for event in EVENTS:
                with self.subTest(state=state, event=event):
                    offer_id = self.offer_in(state)
                    before = offers.offer_path(self.task, offer_id).read_bytes()
                    want = EXPECTED[state][event]
                    if want is None:
                        with self.assertRaises(offers.OfferError):
                            self.run_event(event, offer_id)
                        self.assertEqual(offers.offer_path(self.task, offer_id).read_bytes(), before)
                        continue
                    self.run_event(event, offer_id)
                    after = offers.load(self.task, offer_id)
                    self.assertEqual(after["state"], want)
                    if event in ("approve", "reapprove"):
                        self.assertEqual((after["decision"]["session"], after["decision"]["turn"]), ("s2", "t2"))
                    if event == "supersede":
                        self.assertIsNotNone(after["superseded_by"])
                    if event == "decide_presentation":
                        self.assertEqual(after["presentation_decision"], "chat")

    def test_the_refusal_messages_are_the_ones_callers_know(self):
        approved, revoked = self.offer_in("approved"), self.offer_in("revoked")
        with self.assertRaisesRegex(offers.OfferError, rf"offer #{approved} is approved; only a draft offer can be approved"):
            offers.approve(self.task, approved, "s", "t", "p")
        with self.assertRaisesRegex(offers.OfferError, rf"offer #{revoked} is already revoked"):
            offers.revoke(self.task, revoked)
        with self.assertRaisesRegex(offers.OfferError, rf"offer #{revoked} is revoked; revise the current offer"):
            offers.revise(self.task, revoked, {**BASE, "paths": ["x.ts"]})


class LoadedRecordsAreChecked(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.task = Path(tmp.name) / "docs/plans/2026-12-10-vat"
        self.task.mkdir(parents=True)
        self.offer = offers.create(self.task, BASE)

    def write(self, record) -> None:
        offers.offer_path(self.task, 1).write_text(json.dumps(record), encoding="utf-8")

    def test_a_record_with_a_missing_field_or_unknown_state_is_refused(self):
        cases = {"not an object": [1, 2], "no state": {k: v for k, v in self.offer.items() if k != "state"},
                 "unknown state": {**self.offer, "state": "pending"}, "id as text": {**self.offer, "id": "1"},
                 "id as bool": {**self.offer, "id": True}, "other id": {**self.offer, "id": 2},
                 "canonical as list": {**self.offer, "canonical": []},
                 "decision as text": {**self.offer, "decision": "yes"}}
        for name, record in cases.items():
            with self.subTest(name):
                self.write(record)
                with self.assertRaises(offers.OfferError):
                    offers.load(self.task, 1)

    def test_a_valid_record_still_loads(self):
        self.assertEqual(offers.load(self.task, 1)["state"], "draft")


def contract_states() -> list[str]:
    """The state list in C-OFFER-1's row of docs/RULE-CONTRACTS.md ("state is a, b, c or d")."""
    text = (ROOT / "docs/RULE-CONTRACTS.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| C-OFFER-1 |"))
    found = re.search(r"\bstate is ([a-z, ]+?(?: or [a-z]+))\b", row)
    if not found:
        raise AssertionError("C-OFFER-1 no longer lists its states as \"state is a, b, c or d\"")
    return [s.strip() for s in re.split(r",| or ", found[1]) if s.strip()]


class ContractNamesTheSameStates(unittest.TestCase):

    def test_c_offer_1_lists_the_stored_states_or_their_documented_aliases(self):
        documented = contract_states()
        stored = [offers.STATE_ALIASES.get(name, name) for name in documented]
        unaliased = [name for name in documented if name not in offers.STATES and name not in offers.STATE_ALIASES]
        self.assertEqual(unaliased, [], "C-OFFER-1 names a state offers.py neither stores nor lists in STATE_ALIASES; "
                                        "fix the contract wording or the table")
        self.assertEqual(sorted(stored), sorted(offers.STATES),
                         "C-OFFER-1's state list and offers.STATES differ")

    def test_aliases_point_at_stored_states_only(self):
        self.assertTrue(set(offers.STATE_ALIASES.values()) <= set(offers.STATES))
        self.assertFalse(set(offers.STATE_ALIASES) & set(offers.STATES))


if __name__ == "__main__":
    unittest.main()
