import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/rule-maker/scripts/rules_stamp.py"


class Maintenance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Windows runners can supply a short-name TEMP alias. The cache guard
        # requires the canonical home, just like a real user profile.
        self.home = Path(tmp.name).resolve(strict=True)
        self.root = self.home / "project"
        self.root.mkdir()
        self.agents = self.root / "AGENTS.md"
        self.agents.write_text("Always run the full integration suite after every edit.")

    def scan(self, *args, status=0):
        proc = subprocess.run([sys.executable, "-X", "utf8", "-I", str(SCRIPT), str(self.root),
                               "--maintenance", *args], capture_output=True, encoding="utf8",
                              env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)))
        self.assertEqual(proc.returncode, status, proc.stderr or proc.stdout)
        return json.loads(proc.stdout)

    def test_read_only_then_keep_and_incremental(self):
        first = self.scan()
        self.assertEqual(first["state"], "review")
        self.assertIn("integration", str(first["signals"]))
        self.assertFalse((self.home / ".workflow-axa").exists())
        self.scan("--record", "keep", first["key"])
        self.assertEqual(self.scan()["state"], "quiet")
        (self.root / "CLAUDE.md").write_text("Never run integration tests for copy.")
        changed = self.scan()
        self.assertEqual(changed["changed"], ["CLAUDE.md"])
        self.assertTrue(changed["conflicts"])
        self.scan("--record", "keep", first["key"], status=2)
        self.assertEqual(self.scan()["state"], "review")
        self.assertEqual(self.agents.read_text(), "Always run the full integration suite after every edit.")

    def test_skill_change_deletion_and_scope(self):
        skill = self.root / ".claude/skills/check/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("Use TLA+ formal verification for any change.")
        self.assertIn("formal", str(self.scan()["signals"]))
        self.scan("--record", "keep", self.scan()["key"])
        skill.unlink()
        self.assertEqual(self.scan()["changed"], [".claude/skills/check/SKILL.md"])
        nested = self.root / "src/AGENTS.md"
        nested.parent.mkdir()
        nested.write_text("Always run Playwright.")
        self.assertIn("browser", str(self.scan("--source", "src/AGENTS.md")["signals"]))
        self.scan("--source", "../outside", status=2)

    def test_changed_version_and_ahead(self):
        self.agents.write_text("workflow-axa rules checked: 1.9.2 (2026-10-10)")
        result = self.scan()
        self.assertEqual(result["stamp"], "behind")
        self.assertIn("1.10.0", result["updates"])
        self.assertNotIn("1.9.2", result["updates"])
        self.agents.write_text("workflow-axa rules checked: 99.0.0 (2026-10-10)")
        self.assertEqual(self.scan()["state"], "ahead")

    def test_unreadable_data_and_corrupt_cache(self):
        self.scan("--record", "keep", self.scan()["key"])
        cache = next((self.home / ".workflow-axa/maintenance").glob("*.json"))
        self.assertNotIn("Always run", cache.read_text())
        cache.write_text("[]")
        self.assertEqual(self.scan()["state"], "review")
        self.agents.write_bytes(b"\xff")
        self.assertEqual(self.scan(status=2)["state"], "incomplete")

    def test_no_rules_and_project_isolation(self):
        self.scan("--record", "keep", self.scan()["key"])
        self.root = self.home / "other"
        self.root.mkdir()
        self.assertEqual(self.scan()["state"], "empty")
        (self.root / "AGENTS.md").write_bytes(self.agents.read_bytes())
        self.assertEqual(self.scan()["state"], "review")

    def test_receipt_is_not_a_project_stamp(self):
        self.agents.write_text("workflow-axa rules checked: 1.9.2 (2026-10-10)")
        result = self.scan()
        self.scan("--record", "clear", result["key"])
        self.assertEqual(self.scan()["state"], "quiet")
        self.assertEqual(self.scan()["stamp"], "behind")
        self.agents.write_text("Run the full E2E suite before release.")
        self.assertEqual(self.scan()["state"], "review")

    def test_no_instruction_text_leaks_and_no_marketing_heading(self):
        self.agents.write_text("# Formal verification before release\nAlways run Playwright. PRIVATE_TOKEN")
        scan = self.scan()
        self.assertNotIn("PRIVATE_TOKEN", str(scan))
        self.assertEqual(scan["signals"], [["browser", "AGENTS.md", 2]])
