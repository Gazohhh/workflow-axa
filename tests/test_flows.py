"""The flow recipes and their index (T9 of docs/plans/2026-11-15-workflow-redesign, contract C-FLOW-1)."""
from __future__ import annotations

import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from tools.validate import ROOT, flow_index_errors, registered_names, validate_package
from budgets import assert_within
from live_results import assert_result

FLOWS = ROOT / "skills/workflow/flows"
RECIPES = ("bug", "feature", "new-project", "ui", "refactor", "architecture", "performance", "migration", "docs-tests")


def copy_package(destination: Path) -> Path:
    return Path(shutil.copytree(ROOT, destination, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", ".artifacts", ".local-fixtures", "dist", "plans", "archive")))


class FlowIndexTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.clean = copy_package(Path(cls.tmp.name) / "clean")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def candidate(self) -> Path:
        return Path(shutil.copytree(self.clean, Path(tempfile.mkdtemp(dir=self.tmp.name)) / "c"))

    def errors(self, root):
        return flow_index_errors(root, registered_names(root))

    def test_the_nine_recipes_are_indexed_and_valid(self):
        self.assertEqual(sorted(p.stem for p in FLOWS.glob("*.md") if p.name not in ("INDEX.md", "TEMPLATE.md")),
                         sorted(RECIPES))
        self.assertEqual(self.errors(ROOT), [])

    def test_a_recipe_without_a_row_fails(self):
        root = self.candidate()
        (root / "skills/workflow/flows/extra.md").write_text(
            "---\nname: extra\nuses: [tdd]\nfallbacks: [Direct check]\napproval-exceptions: none\n---\n# Extra\n",
            encoding="utf-8")
        self.assertTrue(any("extra.md has no row" in e for e in self.errors(root)))

    def test_a_duplicate_row_fails(self):
        root = self.candidate()
        index = root / "skills/workflow/flows/INDEX.md"
        text = index.read_text(encoding="utf-8")
        row = next(line for line in text.splitlines() if line.startswith("| bug |"))
        index.write_text(text.replace(row, row + "\n| bug | another signal | [bug.md](bug.md) |"), encoding="utf-8")
        self.assertTrue(any("'bug' (bug.md) more than once" in e for e in self.errors(root)))

    def test_a_row_without_a_file_fails(self):
        root = self.candidate()
        (root / "skills/workflow/flows/bug.md").unlink()
        self.assertTrue(any("lists bug.md, which does not exist" in e for e in validate_package(root)))

    def test_an_unregistered_skill_or_a_signals_key_fails(self):
        root = self.candidate()
        path = root / "skills/workflow/flows/bug.md"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("uses: [reproduce-bug, verify-app, blast-radius, tdd, code-review, grilling]", "uses: [tdd, diagnosing-bugs]"), encoding="utf-8")
        self.assertTrue(any("'diagnosing-bugs'" in e for e in self.errors(root)))
        path.write_text(text.replace("approval-exceptions: none", "approval-exceptions: none\nsignals: wrong result"),
                        encoding="utf-8")
        self.assertTrue(any("signals belong in INDEX.md" in e for e in self.errors(root)))

    def test_the_template_and_the_index_are_not_recipes(self):
        root = self.candidate()
        (root / "skills/workflow/flows/TEMPLATE.md").write_text("no frontmatter at all\n", encoding="utf-8")
        self.assertEqual(self.errors(root), [])

    def test_recipes_carry_no_approval_rules_of_their_own(self):
        """Approval rules live in the common process; a recipe states only its approval-exceptions line."""
        for name in RECIPES:
            body = (FLOWS / f"{name}.md").read_text(encoding="utf-8").split("\n---\n", 1)[1]
            with self.subTest(recipe=name):
                self.assertNotRegex(body, r"(?i)\b(?:plan report|review\.html|approval line|gate two)\b")


class FallbackAndRouterTests(unittest.TestCase):
    """T10: FALLBACKS.md (contract C-FB-1) and the router's recipe choice."""

    fallbacks = (ROOT / "skills/workflow/FALLBACKS.md").read_text(encoding="utf-8")
    router = (ROOT / "skills/workflow/SKILL.md").read_text(encoding="utf-8")

    def named(self):
        return set(re.findall(r"^\| [^|]+ \| ([^|]+?) \| [^|]+ \| [^|]+ \|$", self.fallbacks, re.M)) - {"Fallback", "---"}

    def test_thirteen_named_fallbacks_and_six_pause_conditions(self):
        self.assertEqual(len(self.named()), 13)
        pauses = self.fallbacks.split("## What may pause work", 1)[1]
        self.assertEqual(len(re.findall(r"^\d\. ", pauses, re.M)), 6)
        self.assertIn("Fallback: <name> — <substitute>; <evidence>; <remaining limitation>", self.fallbacks)

    def test_every_fallback_a_recipe_names_is_defined(self):
        for name in RECIPES:
            head = (FLOWS / f"{name}.md").read_text(encoding="utf-8").split("\n---\n", 1)[0]
            listed = re.search(r"^fallbacks: \[(.*)\]$", head, re.M)[1]
            for fallback in (f.strip() for f in listed.split(",")):
                with self.subTest(recipe=name, fallback=fallback):
                    self.assertIn(fallback, self.named())

    def test_only_the_ui_recipe_loads_ui_design(self):
        """No backend case loads UI files: ui-design comes only from the ui playbook or the UI modifier."""
        for name in RECIPES:
            head = (FLOWS / f"{name}.md").read_text(encoding="utf-8").split("\n---\n", 1)[0]
            with self.subTest(recipe=name):
                self.assertEqual("ui-design" in head, name == "ui")
        self.assertIn("Load `ui-design` only for the ui playbook or the UI modifier", self.router)

    def test_the_router_asks_one_question_only_when_not_sure(self):
        self.assertIn("*Fix something broken · Add or change a feature · Start a new project · Only investigate*",
                      self.router)
        self.assertIn("Ask at most once for the task, and once more for each later revision that changes, or may "
                      "change, the kind of work.", self.router)
        self.assertIn("`Playbook: <name> (<plain meaning>) — <reason tied to this request>. Say so if you meant "
                      "something else.`", self.router)
        clarify = (ROOT / "skills/workflow-clarify/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("apply `../workflow/SKILL.md` §3 before tracing: pick the playbook and show its `Playbook:` line", clarify)
        resume = (ROOT / "skills/resume/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Reconcile and show the task's playbook as `../workflow/SKILL.md` §3 says", resume)
        self.assertIn("repeat it at the top of that turn's final message or first question round", self.router)
        self.assertIn("until it is answered, only read-only work continues", self.router)
        self.assertIn("its presentation ends the reply and its question is the state line: put nothing after it",
                      self.router)
        folder = (ROOT / "skills/workflow/TASK-FOLDER.md").read_text(encoding="utf-8")
        self.assertIn("- Playbook: <name; modifiers or none>", folder)
        self.assertIn("with no task folder yet, record both once the folder exists", folder)
        self.assertIn("Never ask small versus complex bug", self.router)
        self.assertIn("[flows/INDEX.md](flows/INDEX.md)", self.router)
        self.assertIn("[FALLBACKS.md](FALLBACKS.md)", self.router)


class FlowPromptTests(unittest.TestCase):
    """Labelled prompts (classification) and one behavioural case per recipe, for observed host runs."""

    data = json.loads((ROOT / "tests/behavioral/flows.json").read_text(encoding="utf-8"))

    def test_every_recipe_has_three_prompts_and_one_case(self):
        for name in RECIPES:
            with self.subTest(recipe=name):
                self.assertGreaterEqual(sum(p["recipe"] == name for p in self.data["prompts"]), 3)
                cases = [c for c in self.data["cases"] if c["recipe"] == name]
                self.assertEqual(len(cases), 1)
                self.assertTrue(cases[0]["expect"])

    def test_routing_cases_cover_the_visible_pick_and_none_counts_as_run(self):
        ids = [c["id"] for c in self.data["routing_cases"]]
        self.assertEqual(len(ids), len(set(ids)))
        for required in ("R-direct-clarify", "R-changed-kind-question", "R-resume-pending", "R-legacy-resume"):
            self.assertIn(required, ids)
        for case in self.data["routing_cases"]:
            with self.subTest(case=case["id"]):
                self.assertEqual(case["mode"], "live-host")
                assert_result(self, case)
                self.assertTrue(case["scenario"] and case["expect"])

    def test_each_recipe_names_the_blast_radius_method_where_its_steps_meet_it(self):
        """Agreement 1 R5: every recipe except new-project points to the method, by a path that resolves."""
        method = (ROOT / "skills/blast-radius/BLAST-RADIUS.md").resolve()
        steps = {"bug": ("Review",), "feature": ("Trace the journeys and callers", "Check the integration"),
                 "ui": ("other screens", "at least one of them"), "refactor": ("Map the contract", "Prove equivalence"),
                 "migration": ("Inventory consumers", "Prepare"), "performance": ("must not change", "cache"),
                 "architecture": ("Where grep stops", "no proof"), "docs-tests": ("Check the real contract", "Validate")}
        for name in RECIPES:
            text = (FLOWS / f"{name}.md").read_text(encoding="utf-8")
            found = re.findall(r"`((?:\.\./)+blast-radius/BLAST-RADIUS\.md)`", text)
            with self.subTest(recipe=name):
                if name == "new-project":
                    self.assertEqual([], found)
                    continue
                self.assertTrue(found)
                self.assertEqual({method}, {(FLOWS / f).resolve() for f in found})
                lines = [l for l in text.splitlines() if "BLAST-RADIUS.md" in l]
                for word in steps[name]:
                    self.assertTrue(any(word in l for l in lines), f"{name}: no pointer line mentions {word!r}")

    def test_blast_radius_cases_are_observed_runs_only(self):
        """Agreement 1 R10/R12: hidden consumers, denied probes, local changes, the Inspect question, combined tickets."""
        ids = [c["id"] for c in self.data["blast_radius_cases"]]
        self.assertEqual(len(ids), len(set(ids)))
        for required in ("BR-hidden-consumer", "BR-denied-probe", "BR-local-none", "BR-inspect-question",
                         "BR-combined-tickets"):
            self.assertIn(required, ids)
        for case in self.data["blast_radius_cases"]:
            with self.subTest(case=case["id"]):
                self.assertEqual(case["mode"], "live-host")
                assert_result(self, case)
                self.assertTrue(case["scenario"] and case["expect"])
        inspect = [p["prompt"] for p in self.data["prompts"] if p["recipe"] == "inspect"]
        self.assertIn("What could renaming the status column on orders break?", inspect)

    def test_labels_name_a_recipe_or_a_router_mode_and_nothing_counts_as_run(self):
        allowed = set(RECIPES) | {"inspect", "ask"}
        for prompt in self.data["prompts"]:
            self.assertIn(prompt["recipe"], allowed)
            self.assertLessEqual(set(prompt["modifiers"]), {"ui", "security", "compatibility"})
        for case in self.data["cases"]:
            self.assertEqual(case["mode"], "live-host")
            assert_result(self, case)

    def test_recipe_steps_are_short_labelled_lines_for_the_todo_list(self):
        """docs/plans/2026-11-19-workflow-speed R5: execute copies each recipe's numbered steps into the todo list."""
        for name in RECIPES:
            steps = re.findall(r"^\d+\. (.*)$", (FLOWS / f"{name}.md").read_text(encoding="utf-8"), re.M)
            with self.subTest(recipe=name):
                self.assertTrue(steps)
                for step in steps:
                    self.assertTrue(step.startswith("**"), step)
                    assert_within(self, "recipe_step", len(step.split()), step)

    def test_the_index_rows_match_the_labels(self):
        rows = re.findall(r"^\| ([\w-]+) \|", (FLOWS / "INDEX.md").read_text(encoding="utf-8"), re.M)
        self.assertEqual(sorted(r for r in rows if r != "Playbook"), sorted(RECIPES))


class ExecutionTests(unittest.TestCase):
    """docs/plans/2026-11-19-workflow-speed R5: todo list, the bar line and fresh context per ticket."""

    execute = (ROOT / "skills/workflow-execute/SKILL.md").read_text(encoding="utf-8")

    def test_execute_copies_the_recipe_and_tickets_into_the_todo_list(self):
        self.assertIn("Copy the playbook's numbered steps (`workflow/flows/<playbook>.md`) and the approved tickets word "
                      "for word into the host's todo list", self.execute)
        self.assertIn("work from it and mark each item done as it finishes", self.execute)

    def test_every_brief_opens_with_the_bar_line_stated_once(self):
        bar = "The bar in this brief is the whole bar: add no check, gate or review round above it."
        self.assertIn(f"Every subagent brief starts with \"{bar}\"", self.execute)
        self.assertEqual(self.execute.count(bar), 1)
        self.assertIn("pointing to files rather than copying them", self.execute)
        specialists = (ROOT / "skills/workflow/SPECIALISTS.md").read_text(encoding="utf-8")
        self.assertIn("the opening bar line `workflow-execute` \"Briefs\" sets", specialists)
        self.assertNotIn(bar, specialists)

    def test_review_effort_tracks_risk_and_preserves_coverage(self):
        self.assertIn("Keep related tickets in one context", self.execute)
        self.assertIn("Strict", self.execute)
        self.assertIn("one integrated review", self.execute)
        self.assertNotIn("each runs in a fresh worker", self.execute)
        review = (ROOT / "skills/code-review/SKILL.md").read_text(encoding="utf-8")
        for rule in ("Fast", "Standard", "Strict", "one reviewer", "both axes"):
            self.assertIn(rule, review)

    def test_routine_work_batches_updates_and_asks_once(self):
        def read(name):
            return (ROOT / "skills/workflow" / name).read_text(encoding="utf-8")
        self.assertIn("one implementation approval", read("VISUAL-REVIEW.md"))
        self.assertIn("material change", read("VISUAL-REVIEW.md"))
        self.assertIn("one batch", read("TASK-FOLDER.md"))
        self.assertIn("changed inputs", read("TASK-FOLDER.md"))
        self.assertIn("bounded", (ROOT / "skills/workflow-specify/SKILL.md").read_text(encoding="utf-8"))

    def test_the_docs_policy_is_read_only_when_a_ticket_names_a_document(self):
        lines = [l for l in self.execute.splitlines() if "rule-maker/DOCS.md" in l]
        self.assertEqual(1, len(lines))
        self.assertIn("When the ticket's Documents line names a document, update it as `../rule-maker/DOCS.md` says.",
                      lines[0])


class SharedTestSchemas(unittest.TestCase):
    """tests/live_results.py and tests/budgets.json, which the live-case and word-budget tests share."""

    def test_a_recorded_live_result_passes_only_with_its_candidate_and_evidence(self):
        from live_results import evidence_problems
        observed = {"id": "X", "result": "OBSERVED", "candidate": "c2b9ae4",
                    "evidence": "V3 (docs/plans/2026-11-17-spar-owner-in-loop): the checkpoints held."}
        self.assertEqual(evidence_problems({"id": "X", "result": "NOT_RUN"}), [])
        self.assertEqual(evidence_problems(observed), [])
        self.assertTrue(evidence_problems({**observed, "result": "PASSED"}))       # not a known result
        self.assertTrue(evidence_problems({**observed, "candidate": ""}))          # no candidate
        self.assertTrue(evidence_problems({**observed, "evidence": "it worked"}))   # nothing to look up
        self.assertTrue(evidence_problems({**observed, "evidence": "V999 (docs/plans/2026-11-17-spar-owner-in-loop)"}))

    def test_every_budget_has_a_limit_a_rule_and_a_reason(self):
        from budgets import BUDGETS, assert_within
        self.assertTrue(BUDGETS)
        for name, entry in BUDGETS.items():
            with self.subTest(budget=name):
                self.assertIsInstance(entry["limit"], int)
                self.assertIn(entry["rule"], ("at most", "below"))
                self.assertTrue(entry["measures"].strip() and entry["why"].strip())
                limit = entry["limit"]
                assert_within(self, name, limit - 1)
                with self.assertRaises(AssertionError):
                    assert_within(self, name, limit + 1)
                if entry["rule"] == "at most":
                    assert_within(self, name, limit)
                else:
                    with self.assertRaises(AssertionError):
                        assert_within(self, name, limit)


if __name__ == "__main__":
    unittest.main()
