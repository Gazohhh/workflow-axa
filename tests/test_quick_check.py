"""tools/quick_check.py selects the test modules related to changed files; tools/run_shards.py splits, runs and adds
up test modules in parallel processes. Synthetic packages keep these fast; one small real run checks the plumbing."""

from __future__ import annotations

import fnmatch
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from tools import quick_check as qc
from tools import run_shards as rs
from tools import verification_summary as vs

ROOT = Path(__file__).resolve().parents[1]


def package(tmp: str, modules: dict[str, str]) -> Path:
    root = Path(tmp)
    (root / "tests").mkdir()
    for name, source in modules.items():
        (root / "tests" / f"{name}.py").write_text(textwrap.dedent(source), encoding="utf-8")
    return root


class Selection(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = package(tmp.name, {
            "test_hook": 'HOOK = ROOT / "hooks" / "approval.py"\n',
            "test_path": 'cmd = "${CLAUDE_PLUGIN_ROOT}/hooks/approval.py"\n',
            "test_imports": "from tools import build_release as br\nimport offers_helper\n",
            "test_readme": 'text = (ROOT / "README.md").read_text()\n',
            "test_tests_readme": 'text = (ROOT / "tests/README.md").read_text()\n',
            "test_skill": 'path = ROOT / "skills/workflow/SKILL.md"\n',
            "test_other_skill": 'path = ROOT / "skills/workflow-clarify/SKILL.md"\n',
            "test_lookalike": 'name = "myapproval.py"\nother = "approval.pyc"\n',
            "test_unrelated": "x = 1\n",
        })
        self.tracked = ["hooks/approval.py", "tools/build_release.py", "README.md", "tests/README.md",
                        "skills/workflow/SKILL.md", "skills/workflow-clarify/SKILL.md", "offers_helper.py"]

    def select(self, *changed):
        return qc.select(list(changed), self.root, self.tracked)

    def test_a_module_that_names_the_file_is_selected(self):
        self.assertEqual(set(self.select("hooks/approval.py")), {"test_hook", "test_path"})

    def test_a_longer_name_that_contains_it_is_not(self):
        self.assertNotIn("test_lookalike", self.select("hooks/approval.py"))

    def test_an_import_of_the_module_name_selects(self):
        self.assertIn("test_imports", self.select("tools/build_release.py"))
        self.assertIn("test_imports", self.select("offers_helper.py"))

    def test_a_shared_name_matches_only_its_own_path(self):
        self.assertEqual(set(self.select("README.md")), {"test_readme"})
        self.assertEqual(set(self.select("tests/README.md")), {"test_tests_readme"})
        self.assertEqual(set(self.select("skills/workflow/SKILL.md")), {"test_skill"})

    def test_a_changed_test_module_selects_itself_and_windows_separators_work(self):
        self.assertEqual(set(self.select("tests\\test_unrelated.py")), {"test_unrelated"})

    def test_the_table_adds_modules_that_do_not_name_the_file(self):
        original = qc.RELATED
        qc.RELATED = {"skills/spar/": ("test_unrelated", "test_missing")}
        try:
            chosen = self.select("skills/spar/SKILL.md")
        finally:
            qc.RELATED = original
        self.assertIn("test_unrelated", chosen)
        self.assertNotIn("test_missing", chosen)  # a table entry for a module that is not there is ignored

    def test_nothing_changed_selects_nothing(self):
        self.assertEqual(self.select(), {})

    def test_every_table_entry_names_real_modules_and_paths(self):
        modules = set(rs.discover(ROOT))
        tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True).stdout.split()
        for key, related in qc.RELATED.items():
            with self.subTest(path=key):
                self.assertLessEqual(set(related), modules)
                exists = (ROOT / key).exists() or any(path.startswith(key) for path in tracked)
                self.assertTrue(exists, key)

    def test_the_real_selection_for_the_approval_hook(self):
        chosen = qc.select(["hooks/approval.py"], ROOT)
        for module in ("test_approval_hook", "test_phase_gate_hook", "test_shadow_comparison", "test_session_failures"):
            self.assertIn(module, chosen)
        self.assertNotIn("test_flowcharts", chosen)


class Planning(unittest.TestCase):
    def test_partition_places_every_module_exactly_once_and_balances(self):
        seconds = {f"test_{i}": float(i) for i in range(1, 30)}
        groups = rs.partition(list(seconds), seconds, 4)
        flat = [m for g in groups for m in g]
        self.assertEqual(sorted(flat), sorted(seconds))
        totals = [sum(seconds[m] for m in g) for g in groups]
        self.assertLessEqual(max(totals) - min(totals), max(seconds.values()))
        self.assertEqual(groups, rs.partition(list(reversed(list(seconds))), seconds, 4))  # same input order-free

    def test_estimate_gives_unknown_modules_the_median(self):
        self.assertEqual(rs.estimate(["a", "b", "c", "d"], {"a": 10, "b": 20, "c": 30}),
                         {"a": 10, "b": 20, "c": 30, "d": 20})
        self.assertEqual(rs.estimate(["a", "d"], {"a": 10, "b": 20, "c": 30}), {"a": 10, "d": 20})  # all recorded
        self.assertEqual(rs.estimate(["a"], {}), {"a": rs.DEFAULT_SECONDS})

    def split(self, module, ids, seconds, known=None):
        units = rs.split_module(module, ids, seconds, 10.0, known)
        covered = []
        for unit in units:
            for test_id in ids:
                # unittest -k matches a wildcard pattern against module.Class.test with fnmatchcase
                if any(fnmatch.fnmatchcase(test_id, p) for p in unit.patterns):
                    covered.append(test_id)
        self.assertEqual(sorted(covered), sorted(ids))  # every test runs, and only once
        return units

    def test_a_split_covers_every_test_once_and_keeps_small_classes_whole(self):
        ids = [f"test_m.Big.test_{i}" for i in range(12)] + ["test_m.Small.test_a", "test_m.Small.test_b"]
        units = self.split("test_m", ids, 70.0)
        self.assertGreater(len(units), 1)
        self.assertTrue(any(u.patterns == ("*.Small.*",) or "*.Small.*" in u.patterns for u in units))

    def test_recorded_slow_tests_get_their_own_units(self):
        ids = [f"test_m.C.test_{i}" for i in range(6)]
        units = self.split("test_m", ids, 60.0, {"test_m.C.test_0": 40.0})
        alone = [u for u in units if u.patterns == ("*.C.test_0",)]
        self.assertEqual(len(alone), 1)
        self.assertAlmostEqual(alone[0].estimate, 40.0)

    def test_a_timing_class_runs_serially_and_apart(self):
        ids = ["test_hook_speed.ReadOnlyTiming.test_t", "test_hook_speed.Other.test_a", "test_hook_speed.Other.test_b"]
        units = self.split("test_hook_speed", ids, 90.0)
        serial = [u for u in units if u.serial]
        self.assertEqual([u.patterns for u in serial], [("*.ReadOnlyTiming.*",)])
        self.assertTrue(all("ReadOnlyTiming" not in p for u in units if not u.serial for p in u.patterns))


class Output(unittest.TestCase):
    def test_durations_are_read_from_unittest_section(self):
        output = ("x (m.C.x) ... ok\n\nSlowest test durations\n" + "-" * 70 + "\n"
                  "2.500s     x (m.C.x)\n0.001s     y (m.C.y)\n\n" + "-" * 70 + "\nRan 2 tests in 2.5s\n\nOK\n")
        self.assertEqual(rs.parse_durations(output), {"m.C.x": 2.5, "m.C.y": 0.001})
        self.assertEqual(rs.parse_durations("2.5s     x (m.C.x)\n"), {})  # only inside that section

    def test_combined_output_reads_as_one_unittest_run(self):
        unit = lambda name, out, code=0: rs.UnitResult(rs.Unit(name), code, out, 1.0, *rs.parse_counts(out))
        results = [unit("test_a", "t (test_a.C.t) ... ok\n\nRan 3 tests in 1s\n\nOK (skipped=1)\n"),
                   unit("test_b", "t (test_b.C.t) ... FAIL\n\nRan 2 tests in 1s\n\nFAILED (failures=1, errors=1)\n", 1)]
        combined = "".join(rs.demote(r.output) for r in results) + rs.summary(results, 2.0)[0]
        totals = vs.parse_unittest(combined)
        self.assertEqual((totals.ran, totals.failed, totals.skipped), (5, 2, 1))
        self.assertFalse(rs.summary(results, 2.0)[1])
        self.assertTrue(rs.summary(results[:1], 1.0)[1])
        self.assertFalse(rs.summary([unit("test_c", "\nRan 0 tests in 0s\n\nOK\n")], 0.1)[1])  # nothing ran

    def test_a_crash_without_summary_counts_as_an_error(self):
        result = rs.UnitResult(rs.Unit("test_x"), 1, "Traceback", 0.1, 0, {"errors": 1})
        self.assertFalse(result.ok)


class RealRuns(unittest.TestCase):
    """The runner on a stand-in package: a passing, a failing and a split module; then quick_check's exit code."""

    def test_runs_split_and_reports_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = package(tmp, {
                "test_good": """
                    import unittest
                    class A(unittest.TestCase):
                        def test_one(self): pass
                        def test_two(self): pass
                    class B(unittest.TestCase):
                        def test_three(self): pass
                    """,
                "test_bad": """
                    import unittest
                    class A(unittest.TestCase):
                        def test_fails(self): self.fail("expected")
                    """,
            })
            (root / "tests/timings.json").write_text(json.dumps({"seconds": {"test_good": 500, "test_bad": 1}}),
                                                    encoding="utf-8")
            units = rs.plan(["test_good", "test_bad"], root, {"test_good": 500.0, "test_bad": 1.0}, jobs=4,
                            split_over=60, chunk=1)
            self.assertGreater(len([u for u in units if u.module == "test_good"]), 1)
            results = rs.run_units(units, root, jobs=4)
            self.assertEqual(sum(r.ran for r in results), 4)
            self.assertEqual([r.module for r in results if not r.ok], ["test_bad"])
            # quick_check's slow tests: a skipped id is left out even from a module too short to split.
            kept = rs.plan(["test_good", "test_bad"], root, {"test_good": 1.0, "test_bad": 1.0}, jobs=1,
                           skip=frozenset({"test_good.A.test_one", "test_bad.A.test_fails"}))
            self.assertEqual([r.ran for r in rs.run_units(kept, root, jobs=2)], [2])
            done = subprocess.run([sys.executable, "-X", "utf8", "-I", str(ROOT / "tools/run_shards.py"), "--root",
                                   str(root), "test_good"], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertRegex(done.stdout, r"\nRan 3 tests in [\d.]+s\n\nOK\n")
            done = subprocess.run([sys.executable, "-X", "utf8", "-I", str(ROOT / "tools/run_shards.py"), "--root",
                                   str(root)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 1)
            self.assertIn("Failing units: test_bad", done.stdout)


if __name__ == "__main__":
    unittest.main()
