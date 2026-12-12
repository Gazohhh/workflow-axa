"""Revisions bind the displayed difference to the previous decision and the new scope."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("offer_revisions", ROOT / "skills/workflow/scripts/offers.py")
offers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(offers)


class RevisionPresentation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.task = Path(tmp.name) / "docs/plans/feature"
        self.task.mkdir(parents=True)
        self.scope = {"behaviour": "Update the balance.", "paths": ["src/a", "src/b"],
                      "delegable_paths": ["src/b"], "operations": ["git commit"],
                      "delegable_operations": ["git commit"], "checks": ["run tests"]}
        offers.create(self.task, self.scope)

    def test_only_the_extension_and_its_provenance_are_shown(self):
        prior = offers.approve(self.task, 1, "session", "turn", "presentation")
        new = offers.extend(self.task, 1, {"behaviour": "Check the balance.", "paths": ["tests/a"]})
        for question in (True, False):
            text = offers.presentation(new, self.task, question=question)
            self.assertNotIn("src/a", text)
            self.assertNotIn("Update the balance.", text)
            self.assertNotIn("run tests", text)
            for value in (prior["hash"], new["hash"], "Check the balance.", "tests/a", "offer-2.json"):
                self.assertIn(value, text)

    def test_removals_changed_authority_and_replacement_are_explicit(self):
        offers.approve(self.task, 1, "session", "turn", "presentation")
        new = offers.revise(self.task, 1, {"behaviour": "Adjust **only** the bill.", "paths": ["src/a"],
                                           "checks": ["run another test"], "operations": ["git push"],
                                           "delegable_paths": ["src/a"], "exclusions": ["database"],
                                           "conditions": ["offline"], "lightweight": True})
        text = offers.presentation(new, self.task)
        for value in (r"Adjust \*\*only\*\* the bill.", "Lightweight edit: yes", "Protected actions, added: `git push`",
                      "Files allowed to change, removed: `src/b`", "Protected actions, removed: `git commit`",
                      "Delegable files, removed: `src/b`", "Delegable files, added: `src/a`",
                      "Delegable protected actions, removed: `git commit`", "Excluded, added: database",
                      "Conditions, added: offline", "Required checks, removed: run tests",
                      "Required checks, added: run another test"):
            self.assertIn(value, text)

    def test_changed_reference_invalidates_the_display_and_bad_bases_fall_back_to_full(self):
        offers.approve(self.task, 1, "session", "turn", "presentation")
        new = offers.extend(self.task, 1, {"behaviour": "Check.", "paths": ["tests/a"]})
        prior = offers.load(self.task, 1)
        original = offers.presentation(new, self.task)
        path = offers.offer_path(self.task, 1)
        path.write_text(json.dumps(dict(prior, decision=dict(prior["decision"], turn="other"))), encoding="utf-8")
        self.assertNotEqual(original, offers.presentation(new, self.task))
        for update in ({"hash": "bad"}, {"decision": None}, {"decision": {"turn": "a"}},
                       {"superseded_by": 4}, {"state": "revoked"}, {"task": "other"}):
            with self.subTest(update=update):
                path.write_text(json.dumps(dict(prior, **update)), encoding="utf-8")
                self.assertIsNone(offers.revision_base(new, self.task))
                self.assertIn("run tests", offers.presentation(new, self.task))
        path.unlink()
        self.assertIn("run tests", offers.presentation(new, self.task))

    def test_full_fallback_is_persisted_only_for_drafts(self):
        offers.approve(self.task, 1, "session", "turn", "presentation")
        new = offers.extend(self.task, 1, {"behaviour": "Check.", "paths": ["tests/a"]})
        output = io.StringIO()
        args = ["present", str(self.task), "2", "--full", "--question"]
        with contextlib.redirect_stdout(output):
            self.assertEqual(0, offers.main(args))
        full = offers.load(self.task, 2)
        self.assertEqual(full["hash"], new["hash"])
        self.assertIn("run tests", output.getvalue())
        self.assertTrue(output.getvalue().endswith(offers.presentation(full, self.task, question=True)))
        self.assertIsNone(offers.revision_base(full, self.task))
        offers.approve(self.task, 2, "s", "t", "p")
        with contextlib.redirect_stdout(output):
            self.assertEqual(1, offers.main(args))

    def test_unapproved_predecessor_cannot_produce_a_compact_offer(self):
        new = offers.extend(self.task, 1, {"behaviour": "Check.", "paths": ["tests/a"]})
        self.assertIsNone(offers.revision_base(new, self.task))
        self.assertIn("run tests", offers.presentation(new, self.task))
