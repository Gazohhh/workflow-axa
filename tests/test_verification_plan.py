import runpy
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/workflow/scripts/verification_plan.py"


class VerificationPlanTests(unittest.TestCase):
    def setUp(self):
        self.plan = runpy.run_path(str(SCRIPT))["plan"]
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "model").write_bytes(b"v1")
        self.job = dict(command="verify balance", covers=["balance"], seconds=1200,
                        inputs=["model"], environment="tool 1, isolated", deterministic=True)

    def select(self, effects, **kwargs):
        data = dict(effects=effects, affected=["balance"], checks=[self.job])
        return self.plan({**data, **kwargs}, self.root)

    def test_copy_and_payment(self):
        self.assertEqual(self.select(["copy"])["level"], 0)
        self.assertEqual(self.select(["copy", "business"])["level"], 3)
        self.assertEqual(self.select(["concurrency", "business"])["level"], 4)
        self.assertEqual(self.select(["presentation"])["level"], 1)
        self.assertEqual(self.select(["behavior"])["level"], 2)
        self.assertTrue(self.select(["business"])["reassess"])

    def test_unrelated_and_release_only(self):
        other = dict(self.job, covers=["discount"])
        release = dict(other, release_only=True)
        required = dict(other, required=True)
        checks = [other, release, required]
        result = self.select(["copy"], checks=checks)
        self.assertEqual([x["action"] for x in result["checks"]], ["outside", "defer", "run"])
        final = self.select(["copy"], checks=checks, release=True)
        self.assertEqual(final["level"], 5)
        self.assertEqual(final["checks"][1]["action"], "run")

    def test_reuse_and_invalidation(self):
        def action():
            return self.select(["business"])["checks"][0]["action"]
        row = self.select(["business"])["checks"][0]
        self.job["previous"] = dict(key=row["key"], result="passed", seconds=900)
        self.assertEqual(action(), "verify evidence")
        for field, value in [("command", "verify all"), ("environment", "tool 2"),
                             ("fresh", True), ("deterministic", False), ("required", True),
                             ("inputs", ["missing"]), ("inputs", [])]:
            with self.subTest(field=field):
                self.assertEqual(self.select(["business"], checks=[{**self.job, field:value}])["checks"][0]["action"], "run")
        self.assertEqual(self.select(["business"], release=True)["checks"][0]["action"], "run")
        self.job["previous"]["result"] = "failed"
        self.assertEqual(action(), "run")
        self.job["previous"]["result"] = "passed"
        (self.root / "model").write_bytes(b"v2")
        self.assertEqual(action(), "run")

    def test_unknown_impact_and_failed_checks(self):
        self.job.update(covers=["other"])
        for effects in [[], ["unknown"], ["typo"]]:
            result = self.select(effects)
            self.assertEqual(result["level"], 4)
            self.assertEqual(result["checks"][0]["action"], "run")
        self.job["previous"] = {"result":"failed"}
        self.assertEqual(self.select(["copy"])["checks"][0]["action"], "run")

    def test_no_outside_inputs_or_non_boolean_flags(self):
        self.job.update(inputs=["../outside"])
        self.assertIsNone(self.select(["business"])["checks"][0]["key"])
        with self.assertRaises(ValueError):
            self.select(["copy"], release="false")

    def test_payment_replay_and_estimates(self):
        checks = [
            dict(command="course status", covers=["balance"], previous={"seconds": 39}),
            dict(command="discount suite", covers=["discount"], seconds=1200),
            dict(command="db regression", release_only=True, seconds=1750),
        ]
        planned = self.select(["business", "copy"], checks=checks)
        self.assertEqual([x["action"] for x in planned["checks"]], ["run", "outside", "defer"])
        self.assertEqual(planned["known_serial_seconds"], 39)
        self.assertFalse(planned["reassess"])
        checks[2]["required"] = True
        self.assertTrue(self.select(["business"], checks=checks)["reassess"])

    def test_missing_coverage_and_time(self):
        self.assertTrue(self.select(["copy"], checks=[])["reassess"])
        self.assertTrue(self.select(["copy"], checks=[dict(command="labels")])["reassess"])
        self.assertTrue(self.select(["copy"], affected=[])["reassess"])
        with self.assertRaises(ValueError):
            self.select(["copy"], checks=[dict(command="labels", seconds=-1)])
