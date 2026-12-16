"""Batch offers keep individual requirements and concurrency limits in the displayed decision."""
import json
import tempfile
import unittest
from pathlib import Path

from test_approval_hook import ApprovalHookCase, InProcessMixin, OFFER, offers


def batch():
    return {**OFFER, "delegable_paths": ["src/vat.ts"], "worker_cap": 2,
            "requirements": {f"R{i}": "Show Continue." if i == 8 else f"Keep section {i}."
                             for i in range(1, 11)}}


class BatchOffers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "docs/plans/feature"
        self.folder.mkdir(parents=True)

    def test_only_the_changed_requirement_is_repeated(self):
        data = batch()
        base = offers.create(self.folder, data)
        self.assertIn("Worker cap: 2", offers.presentation(base, self.folder))
        offers.approve(self.folder, 1, "s", "t", "p")
        data["requirements"]["R8"] = "Show Review order."
        replacement = offers.revise(self.folder, 1, data)
        for question in (True, False):
            text = offers.presentation(replacement, self.folder, question=question)
            self.assertIn("R8", text)
            self.assertIn("Show Continue.", text)
            self.assertIn("Show Review order.", text)
            self.assertNotIn("Keep section", text)
            self.assertNotIn("Worker cap", text)
            self.assertIn(base["hash"], text)
        self.assertNotEqual(base["hash"], replacement["hash"])

    def test_removal_addition_and_cap_remain_visible(self):
        data = batch()
        offers.create(self.folder, data)
        offers.approve(self.folder, 1, "s", "t", "p")
        del data["requirements"]["R8"]
        data["requirements"]["R11"] = "Show `Total`\n### Another section"
        del data["worker_cap"]
        text = offers.presentation(offers.revise(self.folder, 1, data), self.folder)
        self.assertIn("R8 removed", text)
        self.assertIn("R11 added", text)
        self.assertNotIn("\n### Another section", text)
        self.assertIn("Worker cap: 2 → off", text)

    def test_extension_preserves_fields_and_pending_revision_shows_full_scope(self):
        previous = offers.create(self.folder, batch())
        more = offers.extend(self.folder, 1, {"behaviour": "Add a note.", "paths": ["notes.md"]})
        for key in ("worker_cap", "requirements"):
            self.assertEqual(previous["canonical"][key], more["canonical"][key])
        text = offers.presentation(more, self.folder)
        self.assertIn("Worker cap: 2", text)
        self.assertIn("Keep section 1.", text)
        self.assertIn("Show Continue.", text)

    def test_unmatched_ids_and_lost_history_explain_the_full_scope(self):
        offers.create(self.folder, batch())
        offers.approve(self.folder, 1, "s", "t", "p")
        replacement = {**batch(), "requirements": {"R20": "Review order."}}
        draft = offers.revise(self.folder, 1, replacement)
        text = offers.presentation(draft, self.folder)
        self.assertIn("No shared requirement IDs", text)
        self.assertIn("src/vat.ts", text)
        offers.approve(self.folder, 2, "s", "u", "q")
        revision = offers.revise(self.folder, 2, {**replacement, "worker_cap": 1})
        offers.offer_path(self.folder, 2).unlink()
        text = offers.presentation(revision, self.folder)
        self.assertIn("could not be verified", text)
        self.assertIn("src/vat.ts", text)
        self.assertIn("Review order.", text)

    def test_only_unchanged_parent_requirements_can_be_delegated(self):
        offers.create(self.folder, batch())
        offers.approve(self.folder, 1, "s", "t", "p")
        child = {"behaviour": "Show the button", "paths": ["src/vat.ts"]}
        with self.assertRaises(offers.OfferError):
            offers.derive(self.folder, 1, {**child, "requirements": {"R8": "A different button"}})
        approved = offers.derive(self.folder, 1, {**child, "requirements": {"R8": "Show Continue."}})
        self.assertEqual({"R8": "Show Continue."}, approved["canonical"]["requirements"])

    def test_legacy_scope_has_no_implied_cap(self):
        old = offers.create(self.folder, {**OFFER, "delegable_paths": ["src/vat.ts"]})
        self.assertNotIn("worker_cap", old["canonical"])
        self.assertNotIn("requirements", old["canonical"])
        self.assertEqual(0, offers.worker_cap(old["canonical"]))
        self.assertNotIn("Worker cap", offers.presentation(old, self.folder))

    def test_invalid_or_unscoped_caps_and_ambiguous_requirements_refused(self):
        for update in ([{"worker_cap": v} for v in (0, -1, 3, 1.0, False, True, None, "1")]
                       + [{"delegable_paths": []}, {"lightweight": True}, {"delegable_paths": ["outside"]}]
                       + [{"requirements": value} for value in (None, {}, [], {"R0": "bad"}, {"R1": ""},
                                                                {"bad\nid": "no"}, {"R1": 2})]):
            with self.subTest(update=update), self.assertRaises(offers.OfferError):
                offers.create(self.folder, {**batch(), **update})
        source = self.folder / "offer.json"
        source.write_text('{"requirements":{"R1":"first","R1":"last"}}', encoding="utf-8")
        with self.assertRaises(offers.OfferError):
            offers.read_input(str(source))

    def test_children_cannot_allocate_an_independent_worker_budget(self):
        offers.create(self.folder, batch())
        offers.approve(self.folder, 1, "s", "t", "p")
        child = {"behaviour": "Check totals", "paths": ["src/vat.ts"], "delegable_paths": ["src/vat.ts"]}
        with self.assertRaises(offers.OfferError):
            offers.derive(self.folder, 1, {**child, "worker_cap": 1})

    def test_legacy_format_cannot_hide_new_fields(self):
        stored = offers.create(self.folder, batch())
        stored.pop("presentation_format")
        offers.offer_path(self.folder, 1).write_text(json.dumps(stored), encoding="utf-8")
        with self.assertRaises(offers.OfferError):
            offers.load(self.folder, 1)


class BatchApproval(InProcessMixin, ApprovalHookCase):
    def test_new_cap_needs_its_own_answer_and_is_bound_to_the_actual_text(self):
        original = offers.create(self.folder, batch())
        rows = self.presented(offer=original)
        rows.owner("approve")
        self.allowed(rows)
        revision = offers.revise(self.folder, original["id"], {**batch(), "worker_cap": 1})
        text = offers.presentation(revision, self.folder)
        self.assertIn("Worker cap: 2 → 1", text)
        rows.say(text.replace("Worker cap: 2 → 1", "Worker cap: 2 → 2"))
        rows.owner("approve")
        self.denied(rows)
        self.presented(rows, revision)
        rows.owner("approve")
        self.allowed(rows)
        rows.owner("approve, except the tests")
        self.denied(rows, "may narrow")
