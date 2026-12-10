"""hooks/lib, the hooks' shared library (audit 2026-12, A1/A2/A3/A6).

- Typing: every def in hooks/lib annotates each argument and its return, with parameterised generics and no string
  annotations. This is the offline half of the strict mypy section for `lib` in pyproject.toml (mypy itself runs only
  in CI and is not installed here).
- Independence: approval.py decides without phase_gate.py. It imports nothing from it, and a plugin copy without
  phase_gate.py gives the same decisions as the full copy for calls outside a legacy task (only run_legacy starts
  phase_gate.py, as its own process).
- The command table (hooks/lib/commands.py) is pure data and its derived lists agree with each other.
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "hooks" / "lib"
BARE_GENERICS = {"dict", "list", "tuple", "set", "frozenset", "type", "Callable", "Iterator", "Iterable", "Pattern",
                 "Match", "Sequence", "Mapping"}


def annotations_of(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[tuple[str, ast.expr | None]]:
    args = node.args
    named = args.posonlyargs + args.args + args.kwonlyargs + [a for a in (args.vararg, args.kwarg) if a]
    out: list[tuple[str, ast.expr | None]] = [(a.arg, a.annotation) for a in named if a.arg not in ("self", "cls")]
    return out + [("return", node.returns)]


def bare_generics(annotation: ast.expr) -> list[str]:
    """Names of generic types used without parameters (`dict`, `re.Pattern`), which strict mypy rejects."""
    subscripted = {id(n.value) for n in ast.walk(annotation) if isinstance(n, ast.Subscript)}
    found = []
    for n in ast.walk(annotation):
        name = n.id if isinstance(n, ast.Name) else n.attr if isinstance(n, ast.Attribute) else None
        if name in BARE_GENERICS and id(n) not in subscripted:
            found.append(name)
    return found


class LibraryIsFullyAnnotated(unittest.TestCase):
    def test_every_def_in_hooks_lib_annotates_its_arguments_and_return(self):
        problems = []
        files = sorted(LIB.glob("*.py"))
        self.assertGreaterEqual(len(files), 8)
        for file in files:
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for name, annotation in annotations_of(node):
                    where = f"{file.name}:{node.lineno} {node.name}({name})"
                    if annotation is None:
                        problems.append(f"{where}: no annotation")
                    elif isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
                        problems.append(f"{where}: string annotation")
                    elif bare_generics(annotation):
                        problems.append(f"{where}: bare {', '.join(bare_generics(annotation))}")
        self.assertEqual(problems, [])

    def test_the_check_itself_catches_each_kind_of_gap(self):
        """Control: the checker flags a missing argument or return annotation, a string annotation and a bare
        generic, and accepts a fully parameterised signature."""
        def gaps(source: str) -> list[str]:
            node = ast.parse(source).body[0]
            assert isinstance(node, ast.FunctionDef)
            out = []
            for name, annotation in annotations_of(node):
                if annotation is None or isinstance(annotation, ast.Constant) and isinstance(annotation.value, str) \
                        or bare_generics(annotation):
                    out.append(name)
            return out
        self.assertEqual(gaps("def f(a, b: int): pass"), ["a", "return"])
        self.assertEqual(gaps("def f(a: 'X') -> None: pass"), ["a"])
        self.assertEqual(gaps("def f(a: dict) -> re.Pattern: pass"), ["a", "return"])
        self.assertEqual(gaps("def f(self, a: dict[str, list[int]], *r: str, **k: int) -> re.Match[str] | None: pass"),
                         [])


class ApprovalNeedsNoPhaseGate(unittest.TestCase):
    def test_approval_imports_nothing_from_phase_gate(self):
        """approval.py imports lib, never phase_gate; the only mention of the file outside text is the command line
        run_legacy starts."""
        tree = ast.parse((ROOT / "hooks" / "approval.py").read_text(encoding="utf-8"))
        imported = {alias.name for n in ast.walk(tree) if isinstance(n, ast.Import) for alias in n.names}
        imported |= {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertFalse({m for m in imported if "phase_gate" in m})
        self.assertIn("lib", {m.split(".")[0] for m in imported})
        uses = [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                and "phase_gate.py" in n.value and len(n.value) < 40]
        self.assertEqual([u.value for u in uses], ["phase_gate.py"])  # str(HERE / "phase_gate.py") in run_legacy
        legacy = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "run_legacy")
        self.assertIn(uses[0], list(ast.walk(legacy)))

    def test_a_copy_without_phase_gate_decides_the_same(self):
        """Process run: the same events against the full plugin and a copy without phase_gate.py give the same
        decisions, so approval.py takes its parsing from hooks/lib."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            full, bare = base / "full", base / "bare"
            for plugin in (full, bare):
                shutil.copytree(ROOT / "hooks", plugin / "hooks", ignore=shutil.ignore_patterns("__pycache__"))
                shutil.copytree(ROOT / "skills", plugin / "skills", ignore=shutil.ignore_patterns("__pycache__"))
            (bare / "hooks" / "phase_gate.py").unlink()
            project = base / "proj"
            (project / ".git").mkdir(parents=True)
            (project / "src").mkdir()
            transcript = base / "t.jsonl"
            transcript.write_text(json.dumps({"type": "user", "uuid": "u1", "message": {
                "role": "user", "content": "<command-name>/workflow</command-name>"}}) + "\n", encoding="utf-8")
            calls = [("Edit", {"file_path": str(project / "src/a.ts"), "old_string": "a", "new_string": "b"}),
                     ("Write", {"file_path": str(project / "src/b.ts"), "content": "x"}),
                     ("Bash", {"command": "echo hi > src/c.txt"}),
                     ("Bash", {"command": "ls src | head -5"}),
                     ("PowerShell", {"command": "Get-ChildItem src | Remove-Item"}),
                     ("PowerShell", {"command": "Get-ChildItem src | Select-Object Name"}),
                     ("Read", {"file_path": str(project / "src/a.ts")})]
            decisions: dict[str, list[str]] = {}
            for name, plugin in (("full", full), ("bare", bare)):
                env = {**os.environ, "WORKFLOW_AXA_GATE_CACHE": str(base / f"cache-{name}"),
                       "WORKFLOW_AXA_HOME": str(base / "home"), "WORKFLOW_AXA_SETTINGS": str(base / "settings.json")}
                out = []
                for tool, data in calls:
                    event = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": data,
                             "cwd": str(project), "transcript_path": str(transcript)}
                    done = subprocess.run([sys.executable, "-X", "utf8", "-I", str(plugin / "hooks" / "approval.py")],
                                          input=json.dumps(event), capture_output=True, text=True, encoding="utf-8",
                                          env=env, timeout=60)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    out.append(json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"]
                               if done.stdout.strip() else "allow")
                decisions[name] = out
            self.assertEqual(decisions["bare"], decisions["full"])
            self.assertEqual(decisions["full"], ["deny", "deny", "deny", "allow", "deny", "allow", "allow"])


class CommandTable(unittest.TestCase):
    def setUp(self):
        if str(ROOT / "hooks") not in sys.path:
            sys.path.insert(0, str(ROOT / "hooks"))
        from lib import commands
        self.c = commands

    def test_the_table_is_pure_data_for_the_fast_path(self):
        """approval.py imports it before deciding the fast path, so it must not import anything."""
        tree = ast.parse((LIB / "commands.py").read_text(encoding="utf-8"))
        imports = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
        self.assertEqual([getattr(n, "module", None) for n in imports], ["__future__"])

    def test_the_derived_lists_agree(self):
        c = self.c
        self.assertLessEqual(c.PIPELINE_WRITERS, set(c.WRITERS))
        self.assertLessEqual(set(c.GIT_READS_FAST), set(c.GIT_READS))
        self.assertFalse(set(c.GIT_READS) & set(c.GIT_WRITES))
        self.assertFalse(set(c.FAST_READ_PROGRAMS) & set(c.WRITE_PROGRAMS))
        self.assertFalse(set(c.FAST_READ_PROGRAMS) & set(c.WRITERS))
        self.assertFalse(set(c.READ_PROGRAMS) & set(c.WRITERS))
        for name, (role, position) in c.WRITERS.items():
            self.assertIn(name, c.writers(role))
            self.assertIn(name, c.positioned(position))


class ShortNamesCompareEqual(unittest.TestCase):
    """A Windows 8.3 short name (C:/Users/RUNNER~1, GitHub's runner temp folder) and the long name are one folder.
    realpath and Git report the long one, so a short spelling used to make a plain SPAR.md look linked and a record in
    the session's own worktree look like another worktree's (both refused)."""

    def setUp(self):
        if os.name != "nt":
            self.skipTest("8.3 short names are Windows only")
        import ctypes
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.long = Path(tmp.name, "a folder with a long name")
        self.long.mkdir()
        buffer = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetShortPathNameW(str(self.long), buffer, len(buffer))
        if not size or "~" not in buffer.value:
            self.skipTest("this volume makes no 8.3 short names")
        self.short = buffer.value
        sys.path.insert(0, str(ROOT / "hooks"))
        self.addCleanup(sys.path.remove, str(ROOT / "hooks"))
        from lib import paths
        self.paths = paths

    def test_a_short_spelling_becomes_the_long_one(self):
        long = Path(os.path.realpath(self.long)).as_posix()
        self.assertEqual(self.paths.key(self.paths.absolute(self.short, "")), self.paths.key(long))
        not_yet = self.short + "\\docs\\spar\\x\\SPAR.md"  # a file still to be written keeps its own tail
        self.assertEqual(self.paths.key(self.paths.absolute(not_yet, "")), self.paths.key(long + "/docs/spar/x/SPAR.md"))

    def test_a_plain_file_under_a_short_name_is_plain(self):
        (self.long / "SPAR.md").write_text("# Spar", encoding="utf-8")
        self.assertTrue(self.paths.plain_file(self.short + "\\SPAR.md"))

    def test_paths_without_a_short_name_are_untouched(self):
        for path in ("C:/plain/path", "/home/x~y", "relative~/x", "C:/no~such~folder/x"):
            self.assertEqual(self.paths.long_name(path), path)


if __name__ == "__main__":
    unittest.main()
