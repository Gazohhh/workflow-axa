"""Rules that were instruction-only, now enforced in code (audit 2026-12, task 3). Each has an allow and a refuse case.

a. Read-only skills and the Inspect route: hooks/approval.py `read_only_problem` (reads read_evidence.scan_reads'
   `skill`, `skill_turns` and `inspect`).
b. Agreement before offer: `record.py offer create` (offers.agreement_missing, phase_gate.agreement_line_problem).
c. Test weakening: completion_check.py `check` warns, without changing its exit code.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_approval_hook import ApprovalHookCase, Rows

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "skills/workflow/scripts/record.py"
spec = importlib.util.spec_from_file_location("completion_check_rule_enforcement",
                                              ROOT / "skills/workflow-deliver/scripts/completion_check.py")
cc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cc
spec.loader.exec_module(cc)


def skill_call(rows: Rows, name: str) -> None:
    """The agent loads a skill with the Skill tool."""
    rows.append({"type": "assistant", "uuid": rows.uid(), "message": {"content": [
        {"type": "tool_use", "id": f"k{rows.n}", "name": "Skill", "input": {"skill": name}}]}})


def write_to(path: Path) -> dict:
    return {"file_path": str(path), "content": "x\n"}


class ReadOnlySkills(ApprovalHookCase):
    """3a: while the latest package skill started is plan-review, interrogate, spar or wait-what, a project write is
    refused with the skill's name, except what that SKILL.md lets it write."""

    def approved(self) -> Rows:
        rows = self.presented()
        rows.owner("yes")
        return rows

    def test_an_approved_write_is_allowed_before_any_read_only_skill(self):
        self.allowed(self.approved())

    def test_plan_review_interrogate_and_spar_refuse_project_writes_until_another_skill_starts(self):
        for name in ("plan-review", "interrogate", "spar", "retro", "reframe", "sharpen", "blast-radius"):
            for start in ("typed", "skill"):
                with self.subTest(skill=name, start=start):
                    rows = self.approved()
                    if start == "typed":
                        rows.owner(f"/workflow-axa:{name} the vat plan")
                    else:
                        skill_call(rows, f"workflow-axa:{name}")
                    self.denied(rows, "is a write, and the active skill is " + name, f"skills/{name}/SKILL.md")
                    rows.owner("thanks, go ahead")  # an owner message alone does not end it
                    self.denied(rows, "the active skill is " + name)
                    skill_call(rows, "workflow-axa:workflow-execute")
                    self.allowed(rows)

    def test_impact_and_terminology_are_strictly_read_only(self):
        for name in ("blast-radius", "reframe", "sharpen"):
            rows = self.approved()
            rows.owner(f"/{name}")
            self.denied(rows, "active skill is " + name, tool="Write",
                        data=write_to(self.folder / "reviews" / "notes.md"))

    def test_their_task_records_stay_writable(self):
        for name in ("plan-review", "interrogate", "spar", "retro"):
            with self.subTest(skill=name):
                rows = self.approved()
                rows.owner(f"/{name}")
                self.allowed(rows, tool="Write", data=write_to(self.folder / "reviews" / "notes.md"))
                self.allowed(rows, tool="Write", data=write_to(self.repo / ".artifacts" / "probe" / "out.txt"))

    def test_spar_writes_only_its_spar_md(self):
        rows = self.approved()
        rows.owner("/workflow-axa:spar should vat round per line")
        self.allowed(rows, tool="Write", data=write_to(self.repo / "docs/spar/2026-12-10-vat/SPAR.md"))
        self.denied(rows, "the active skill is spar", tool="Write",
                    data=write_to(self.repo / "docs/spar/2026-12-10-vat/notes.md"))

    def test_nested_review_and_explicit_return(self):
        rows = self.approved()
        rows.owner("/plan-review review this")
        skill_call(rows, "workflow-axa:codebase-design")
        self.denied(rows, "active skill is plan-review")
        rows.owner("/wait-what")
        self.denied(rows, "active skill is wait-what")
        rows.owner("thanks")
        self.denied(rows, "active skill is plan-review")
        rows.owner("Thanks.\n/workflow fix it")
        self.allowed(rows)

    def test_quoted_routes_and_no_consent(self):
        rows = self.approved()
        rows.owner("/sharpen improve")
        for example in ("> /workflow fix", "```text\n/workflow fix\n```", "    /workflow fix", "Here is an example:\n> /workflow fix"):
            rows.owner(example)
            self.denied(rows, "active skill is sharpen", "/workflow")
        skill_call(rows, "workflow-axa:plan-review")
        self.denied(rows, "active skill is sharpen", tool="Write", data=write_to(self.folder / "notes.md"))
        rows.owner("Thanks.\n/workflow fix it")
        self.allowed(rows)
        rows = self.presented()
        rows.owner("/sharpen improve")
        rows.owner("Thanks.\n/workflow fix it")
        self.denied(rows)

    def test_a_git_operation_is_refused_too(self):
        rows = self.approved()
        rows.owner("/plan-review")
        self.denied(rows, "the active skill is plan-review", tool="Bash", data={"command": 'git commit -m "x"'})

    def test_wait_what_refuses_every_write_until_the_owners_next_message(self):
        rows = self.approved()
        rows.owner("/wait-what")
        self.denied(rows, "the active skill is wait-what", "no edits and no records")
        self.denied(rows, "the active skill is wait-what", tool="Write",
                    data=write_to(self.folder / "reviews" / "notes.md"))  # no records either
        rows.say("In plain words: the offer changes how VAT is rounded.")
        rows.owner("ok, thanks")
        self.allowed(rows)

    def test_a_read_only_skill_holds_without_the_workflow_router(self):
        rows = Rows()
        rows.owner("/workflow-axa:spar an idea")
        self.denied(rows, "the active skill is spar")
        self.allowed(Rows().say("hello"))  # a session with none of them: the hook stays out of the way


class InspectRoute(ApprovalHookCase):
    """3a: the router's route notice `Route: Inspect` keeps the rest of that turn read-only; task records stay
    writable. The route line is a notice in the reply (skills/workflow/SKILL.md §3 step 5): Inspect writes no
    checkpoint, so the notice in the transcript is what the hook reads."""

    def test_inspect_refuses_project_writes_until_the_owner_answers_or_a_recipe_is_routed(self):
        rows = self.presented()
        rows.owner("yes")
        rows.say("Route: Inspect — you asked why VAT differs. Say so if you meant something else.")
        self.denied(rows, "route is Inspect")
        self.allowed(rows, tool="Write", data=write_to(self.folder / "reviews" / "notes.md"))
        rows.say("Playbook: bug fix (repair behaviour) — the owner asked for the fix. Say so if you meant something else.")
        self.allowed(rows)
        rows.say("Route: Inspect — a follow-up question.")
        self.denied(rows, "route is Inspect")
        rows.say("Recipe: bug fix (repair behaviour) — the owner asked for the fix. Say so if you meant something else.")
        self.allowed(rows)
        rows.say("Route: Inspect — a follow-up question.")
        self.denied(rows, "route is Inspect")
        rows.owner("now fix it")
        self.allowed(rows)


class AgreementBeforeOffer(unittest.TestCase):
    """3b: `record.py offer create` waits for the checkpoint's Agreement line (TASK-FOLDER.md grammar)."""

    def create(self, checkpoint: str | None):
        with tempfile.TemporaryDirectory() as tmp:
            task = Path(tmp) / "docs/plans/2026-12-10-t"
            task.mkdir(parents=True)
            if checkpoint is not None:
                (task / "PLAN.md").write_text(f"# T\n\n## Current checkpoint\n\n{checkpoint}\n", encoding="utf-8")
            source = Path(tmp) / "offer.json"
            source.write_text(json.dumps({"behaviour": "b", "paths": ["src/a.ts"]}), encoding="utf-8")
            done = subprocess.run([sys.executable, "-X", "utf8", "-I", str(RECORD), "offer", "create", str(task),
                                   str(source)], capture_output=True, text=True, encoding="utf-8")
            return done, (task / "offers").is_dir() and any((task / "offers").iterdir())

    def test_agreed_waived_legacy_and_not_required_allow_it(self):
        for line in ("agreed (agreement 1, owner 2026-12-10)", "waived by the owner", "legacy",
                     "not required — lightweight", "agreed; awaiting approval"):
            with self.subTest(line=line):
                done, made = self.create(f"- Agreement (gate one): {line}")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("offer #1 draft", done.stdout)
                self.assertTrue(made)

    def test_pending_missing_or_unreadable_refuse_it(self):
        for checkpoint, why in (("- Agreement (gate one): pending", "not agreed"),
                                ("- Agreement (gate one): proposed (agreement 2)", "not agreed"),
                                ("- Agreement (gate one): not agreed yet", "not agreed"),
                                ("- Status: x", "no `- Agreement (gate one):` line"),
                                (None, "no readable PLAN.md")):
            with self.subTest(checkpoint=checkpoint):
                done, made = self.create(checkpoint)
                self.assertEqual(done.returncode, 1)
                self.assertIn("BLOCKED", done.stdout)
                self.assertIn(why, done.stdout)
                self.assertIn("workflow-clarify step 4", done.stdout)
                self.assertFalse(made)


class TestWeakeningWarning(unittest.TestCase):
    """3c: completion_check.py check lists possible test weakening in this task's diff, never blocking."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.write("tests/test_vat.py", "import unittest\n\n\nclass T(unittest.TestCase):\n"
                   "    def test_a(self):\n        self.assertEqual(f(), 1)\n"
                   "        self.assertAlmostEqual(g(), 0.1, places=6)\n        assert h()\n")
        self.write("src/vat.spec.ts", "it('rounds', () => {\n  expect(vat(1)).toBeCloseTo(0.21, 4);\n"
                   "  expect(vat(2)).toBe(0.42);\n});\n")
        self.write("src/a.ts", "one\n")
        self.task = self.root / "docs/plans/2026-12-10-t"
        self.task.mkdir(parents=True)
        self.commit("start")
        cc.baseline(self.root, self.task)

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       check=True, capture_output=True)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def write(self, rel, text):
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).write_text(text, encoding="utf-8")

    def run_check(self):
        done = subprocess.run([sys.executable, "-X", "utf8", "-I",
                               str(ROOT / "skills/workflow-deliver/scripts/completion_check.py"), "check",
                               str(self.root), str(self.task)], capture_output=True, text=True, encoding="utf-8")
        return done.returncode, done.stdout

    def test_strengthened_or_untouched_tests_give_no_warning(self):
        self.write("src/a.ts", "two\n")
        self.write("tests/test_vat.py", (self.root / "tests/test_vat.py").read_text(encoding="utf-8")
                   .replace("places=6", "places=8") + "        self.assertTrue(k())\n")
        self.assertEqual(cc.weakening(self.root, self.task), [])
        code, out = self.run_check()
        self.assertEqual(code, 1)  # never reviewed: coverage decides the exit code, as before
        self.assertNotIn("warning:", out)

    def test_each_weakening_is_listed_and_the_exit_code_is_unchanged(self):
        self.write("tests/test_vat.py", "import unittest\n\n\nclass T(unittest.TestCase):\n"
                   "    @unittest.skip('later')\n    def test_a(self):\n"
                   "        self.assertAlmostEqual(g(), 0.1, places=2)\n")
        self.write("src/vat.spec.ts", "it.only('rounds', () => {\n  expect(vat(1)).toBeCloseTo(0.21, 1);\n});\n")
        self.write("tests/test_new.py", "import pytest\n\n\n@pytest.mark.xfail\ndef test_b():\n    pass\n")
        found = "\n".join(cc.weakening(self.root, self.task))
        for fragment in ("tests/test_vat.py: assertion removed or changed: self.assertEqual(f(), 1)",
                         "tests/test_vat.py: assertion removed or changed: assert h()",
                         "tests/test_vat.py: skip, xfail or focus marker added: @unittest.skip('later')",
                         "tests/test_vat.py: tolerance loosened (places 6 -> 2)",
                         "src/vat.spec.ts: skip, xfail or focus marker added: it.only(",
                         "src/vat.spec.ts: tolerance loosened (toBeCloseTo 4 -> 1)",
                         "src/vat.spec.ts: assertion removed or changed: expect(vat(2)).toBe(0.42);",
                         "tests/test_new.py: skip, xfail or focus marker added: @pytest.mark.xfail"):
            self.assertIn(fragment, found)
        code, out = self.run_check()
        self.assertEqual(code, 1)  # the warnings never change it
        self.assertIn("warning: possible test weakening in this task's diff (not blocking", out)
        sid = cc.snapshot(self.root, self.task, ["tests/test_vat.py", "src/vat.spec.ts", "tests/test_new.py"])
        with open(self.task / "FINDINGS.md", "a", encoding="utf-8") as f:
            f.write(f"- Review {sid}: reviewer-1 (independent) passed: T1\n")
        code, out = self.run_check()
        self.assertEqual(code, 0)  # covered: passes, and still warns
        self.assertIn("warning: tests/test_vat.py: skip, xfail or focus marker added", out)

    def test_a_deleted_test_file_is_listed(self):
        (self.root / "tests/test_vat.py").unlink()
        self.assertIn("tests/test_vat.py: test file deleted", cc.weakening(self.root, self.task))


if __name__ == "__main__":
    unittest.main()
