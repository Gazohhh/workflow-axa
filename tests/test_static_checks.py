"""The static checks of tools/validate.py added for S2 to S6 and A4: code cited by name, owner key phrases, owners
outside task records, existing paths, archive banners and import boundaries. Each check gets a passing and a failing
fixture in a temporary tree; the last class runs every check on this repository."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import validate  # noqa: E402
from tools.validate import ROOT  # noqa: E402

GATE = """\
NAME = 1
LIMIT: int = 2


def scan(path):
    return path


class Project:
    def is_record(self, path):
        return path
"""


class Tree:
    """A temporary repository: files written from a {path: text} map."""

    def __init__(self, test: unittest.TestCase, files: dict[str, str]):
        folder = tempfile.TemporaryDirectory()
        test.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.write(files)

    def write(self, files: dict[str, str]) -> Path:
        for name, text in files.items():
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        return self.root


def context(rows: str) -> str:
    return ("# Terms\n\n## Language\n\n**Offer**:\nWhat the agent asks.\n\n## Rule owners\n\n"
            "| Rule | Owner file | Key phrase |\n|---|---|---|\n" + rows)


class CodeReferences(unittest.TestCase):
    """S2: docs/RULE-CONTRACTS.md and docs/ARCHITECTURE.md cite code by name, never by line number."""

    def check(self, doc: str) -> list[str]:
        root = Tree(self, {"hooks/gate.py": GATE, "docs/RULE-CONTRACTS.md": doc}).root
        return validate.code_reference_errors(root)

    def test_names_that_exist_pass(self):
        self.assertEqual(self.check("Active per `hooks/gate.py` `scan()`, `NAME`, `LIMIT` and `Project.is_record()`; "
                                    "the bare `gate.py` `scan` also resolves; `scan()` alone too.\n"), [])

    def test_line_anchors_and_missing_names_fail(self):
        errors = self.check("See `hooks/gate.py:12` and `:89`, also hooks/gate.py:40.\n"
                            "Then `hooks/gate.py` `gone()` and `hooks/missing.py` `scan`; `vanished()` too.\n")
        self.assertEqual(sum("line anchor" in e for e in errors), 3, errors)
        self.assertTrue(any("defines no `gone()`" in e for e in errors), errors)
        self.assertTrue(any("`hooks/missing.py` does not exist" in e for e in errors), errors)
        self.assertTrue(any("`vanished()` is defined nowhere" in e for e in errors), errors)


class OwnerPhrases(unittest.TestCase):
    """S3: a key phrase is in its owner file and in no other skill file."""

    OWNER = "# Owner\n\nNever install anything unless the owner's **latest words explicitly allow it**.\n"

    def test_owner_holds_the_phrase_and_others_point(self):
        root = Tree(self, {
            "CONTEXT.md": context('| Never install | `skills/rule-maker/rules/CORE.md` | '
                                  '"latest words explicitly allow it" |\n| Other rule | `skills/a/SKILL.md` |  |\n'),
            "skills/rule-maker/rules/CORE.md": self.OWNER,
            "skills/a/SKILL.md": "# A\n\nInstalls follow \"Never install anything\" in CORE.md.\n"}).root
        self.assertEqual(validate.owner_phrase_errors(root), [])

    def test_a_missing_owner_phrase_and_a_restatement_fail(self):
        root = Tree(self, {
            "CONTEXT.md": context('| Never install | `skills/rule-maker/rules/CORE.md` | '
                                  '"latest words explicitly allow it" |\n'),
            "skills/rule-maker/rules/CORE.md": "# Owner\n\nImproving code is not permission to install.\n",
            "skills/a/SKILL.md": "# A\n\nInstall only when the owner's latest\nwords explicitly allow it.\n"}).root
        errors = validate.owner_phrase_errors(root)
        self.assertTrue(any("lacks its key phrase" in e for e in errors), errors)
        self.assertTrue(any(e.startswith("skills/a/SKILL.md restates 'Never install'") for e in errors), errors)

    def test_a_phrase_must_be_quoted(self):
        root = Tree(self, {"CONTEXT.md": context("| Rule | `CONTEXT.md` | unquoted words |\n")}).root
        with self.assertRaises(ValueError):
            validate.read_vocabulary(root)


class OwnerLocations(unittest.TestCase):
    """S4: no owner or contract column points into docs/plans/ or docs/archive/."""

    def tree(self, owner: str, heading: str, line: str) -> Path:
        return Tree(self, {
            "CONTEXT.md": context(f"| A rule | `{owner}` |  |\n"),
            "docs/plans/task/REDESIGN.md": "# Plan\n", "skills/a/SKILL.md": "# A\n",
            "docs/RULE-CONTRACTS.md": f"# Contracts\n\n- {line}\n\n| ID | Contract | {heading} |\n|---|---|---|\n"
                                      "| C-1 | A write needs an offer | §3.4 |\n"}).root

    def test_current_owners_pass(self):
        root = self.tree("skills/a/SKILL.md", "History (REDESIGN.md)", "Owner: `skills/a/SKILL.md`")
        self.assertEqual(validate.owner_location_errors(root), [])

    def test_task_record_owners_fail(self):
        root = self.tree("docs/plans/task/REDESIGN.md", "Owner (REDESIGN.md)", "Owner: `docs/archive/OLD.md`")
        errors = validate.owner_location_errors(root)
        self.assertTrue(any(e.startswith("CONTEXT.md: the owner of 'A rule'") for e in errors), errors)
        self.assertTrue(any("an Owner line names a docs/plans/ or docs/archive/ path" in e for e in errors), errors)
        self.assertTrue(any("column heading names REDESIGN.md" in e for e in errors), errors)


class PathReferences(unittest.TestCase):
    """S5: backticked repository paths in skills, current docs, AGENTS.md and CONTEXT.md exist."""

    FILES = {"skills/a/scripts/run.py": "", "skills/b/scripts/other.py": "", "skills/b/README.md": "# B\n",
             "docs/EVALUATION.md": "# Evaluation\n"}

    def check(self, text: str) -> list[str]:
        root = Tree(self, {**self.FILES, "skills/a/SKILL.md": text}).root
        return validate.path_reference_errors(root, [root / "skills/a/SKILL.md"])

    def test_existing_placeholder_and_history_paths_pass(self):
        text = ("Run `scripts/run.py`, read `../b/README.md`, `docs/EVALUATION.md` and b `scripts/other.py`.\n"
                "Records go to `docs/plans/<task>/PLAN.md`; edit `src/app/main.ts` in the project.\n"
                "The old `tools/vendor_specialists.py` was removed. Plain `PLAN.md` is a generic name.\n"
                "```\npython `scripts/gone.py` in a code block is not read\n```\n")
        self.assertEqual(self.check(text), [])

    def test_stale_paths_fail(self):
        errors = self.check("Run `scripts/gone.py`.\n\n```\nblock\n```\nThen read `docs/MISSING.md`.\n")
        self.assertEqual(errors, ["skills/a/SKILL.md:1: `scripts/gone.py` does not exist.",
                                  "skills/a/SKILL.md:6: `docs/MISSING.md` does not exist."])

    def test_example_records_are_skipped(self):
        root = Tree(self, {"skills/a/examples/TODO.md": "Edit `frontend/x/y.ts`.\n"}).root
        self.assertEqual(validate.path_reference_errors(root), [])


class ArchiveBanners(unittest.TestCase):
    """A4: archived skills cannot load as live skills and say they are archived."""

    def test_flag_and_banner_pass(self):
        root = Tree(self, {
            "docs/archive/skills/old/SKILL.md": "---\nname: old\ndescription: \"x\"\ndisable-model-invocation: true\n"
                                                "---\n\nARCHIVED — not a current rule; see `skills/a/SKILL.md`.\n",
            "docs/archive/CLAUDE-TEST-PROMPT.txt": "ARCHIVED — not a current rule or test prompt.\n\nTEST\n"}).root
        self.assertEqual(validate.archive_errors(root), [])

    def test_missing_flag_and_banner_fail(self):
        root = Tree(self, {"docs/archive/skills/old/SKILL.md": "---\nname: old\ndescription: \"x\"\n---\n\n# Old\n",
                           "docs/archive/CLAUDE-TEST-PROMPT.txt": "TEST ONLY\n"}).root
        errors = validate.archive_errors(root)
        self.assertEqual(len(errors), 3, errors)
        self.assertTrue(any("disable-model-invocation" in e for e in errors), errors)


class ImportBoundaries(unittest.TestCase):
    """S6: hooks stay standard-library-only, nothing reaches into tests/, and cross-folder loads are listed."""

    CROSS = ("import importlib.util\nfrom pathlib import Path\n\n\ndef load():\n"
             "    script = Path(__file__).resolve().parents[1] / 'skills' / 'x' / 'scripts' / 'y.py'\n"
             "    return importlib.util.spec_from_file_location('y', script)\n")

    def test_allowed_imports_and_loads_pass(self):
        root = Tree(self, {
            "hooks/gate.py": "import json, re\nfrom pathlib import Path\nimport helper\n",
            "hooks/helper.py": self.CROSS,
            "skills/s/scripts/a.py": ("import importlib.util\nimport pathlib\n\n_spec = importlib.util."
                                      "spec_from_file_location('b', pathlib.Path(__file__).with_name('b.py'))\n"
                                      "TEXT = '''\nimport requests\n'''\n"),
            "tools/t.py": "import importlib.util\nspec = importlib.util.spec_from_file_location('r', 'skills/r.py')\n"
        }).root
        self.assertEqual(validate.import_boundary_errors(root, {("hooks/helper.py", "load"): "the hook's one parser"}),
                         [])

    def test_boundary_breaks_fail(self):
        root = Tree(self, {
            "hooks/gate.py": "import requests\n",
            "hooks/helper.py": self.CROSS,
            "skills/s/scripts/a.py": "from tools import validate\n",
            "tools/t.py": ("import importlib.util\nfrom pathlib import Path\nimport tests.helpers\nROOT = Path('.')\n"
                           "FIXTURE = ROOT / 'tests' / 'fixture.py'\n\n\ndef fixture():\n"
                           "    return importlib.util.spec_from_file_location('f', FIXTURE)\n"),
        }).root
        errors = validate.import_boundary_errors(root, {("hooks/gone.py", "load"): "stale"})
        for expected in ("hooks/gate.py:1: hooks import only the standard library and hooks/ siblings, not 'requests'.",
                         "skills/s/scripts/a.py:1: skills/ must not import 'tools'.",
                         "tools/t.py:3: tools/ must not import 'tests.helpers'.",
                         "tools/t.py:9: loads a file from tests/.",
                         "tools/validate.py CROSS_LOADS lists hooks/gone.py load(), which loads no outside file."):
            self.assertIn(expected, errors)
        self.assertTrue(any(e.startswith("hooks/helper.py:7: load() loads a file outside its folder") for e in errors),
                        errors)


class ThisRepository(unittest.TestCase):
    """Every static check passes on this repository, and its allowlists name what they cover."""

    def test_the_package_passes_every_static_check(self):
        self.assertEqual(validate.static_check_errors(ROOT), [])

    def test_each_allowlist_entry_has_a_reason(self):
        for table in (validate.CROSS_LOADS, validate.PATH_EXCEPTIONS):
            for entry, reason in table.items():
                with self.subTest(entry=entry):
                    self.assertGreater(len(reason.split()), 4)


if __name__ == "__main__":
    unittest.main()
