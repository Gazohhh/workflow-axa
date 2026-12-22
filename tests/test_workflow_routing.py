import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from validate import directory_errors, skill_entries  # noqa: E402


class WorkflowRouting(unittest.TestCase):
    def test_registered_directory_and_readme(self):
        names = [Path(path).name for path in skill_entries(ROOT)]
        self.assertEqual(directory_errors(ROOT, names), [])
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("(skills/workflow/SKILLS.md)", readme)
        self.assertLess(readme.index("## Install and check"), readme.index("## Start in 60 seconds"))
        for host in ("Claude Code", "Codex", "ChatGPT"):
            self.assertIn(host, readme)

    def test_directory_rejects_missing_duplicate_wrong_mode_and_incomplete_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            skill = root / "skills/workflow"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("---\nname: workflow\n---\n")
            row = "| `workflow` | Automatic | route | example | result | next |"
            (skill / "SKILLS.md").write_text(row)
            error, = directory_errors(root, ["workflow", "another"])
            self.assertIn("Missing ['another']", error)
            for bad in ("", row + "\n" + row, row.replace("Automatic", "Explicit"), row.replace("example", "")):
                (skill / "SKILLS.md").write_text(bad)
                self.assertTrue(directory_errors(root, ["workflow"]))

    def test_reusable_methods_do_not_start_commands(self):
        clarify = (ROOT / "skills/workflow-clarify/SKILL.md").read_text(encoding="utf-8")
        for name in ("reframe", "sharpen"):
            self.assertIn(f"../{name}/METHOD.md", clarify)
            self.assertNotIn(f"../{name}/SKILL.md", clarify)
            self.assertTrue((ROOT / "skills" / name / "METHOD.md").is_file())

    def test_live_symptom_routes_with_and_without_a_fix(self):
        for path in ("SKILL.md", "flows/bug.md"):
            route = (ROOT / "skills/workflow" / path).read_text(encoding="utf-8")
            self.assertIn("verify-app/PROJECT-GUIDE.md", route)
            self.assertIn("reproduce-bug/SKILL.md", route)
        index = (ROOT / "skills/workflow/flows/INDEX.md").read_text(encoding="utf-8")
        self.assertIn("Reframe, Sharpen", index)

    def test_evaluation_pairs_and_sources(self):
        cases = json.loads((ROOT / "tests/behavioral/routing.json").read_text(encoding="utf-8"))
        self.assertEqual(set(cases), {"handoff", "terms", "measurement", "guide", "late", "host", "workers", "reader"})
        for pair in cases.values():
            self.assertNotEqual(pair["positive"], pair["negative"])
            self.assertTrue(pair["expect"] and pair["avoid"])
            self.assertTrue((ROOT / pair["source"]).is_file())
