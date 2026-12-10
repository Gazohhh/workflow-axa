#!/usr/bin/env python3
"""Fast feedback: run tools/validate.py and only the test modules related to the changed files.

Changed files default to `git diff --name-only HEAD` plus untracked, not-ignored files; `--staged`
reads the index instead (the pre-commit hook), or name files as arguments. A module is selected
when RELATED maps a changed path to it, when it is itself a changed test module, or when its
source names the changed file: its repository path, its file name when no other tracked file has
that name (else its last two path parts), or, for a Python file, an import of its module name.
validate.py always runs. Modules run in parallel processes through tools/run_shards.py, split
into classes or single tests where tests/timings.json says they are slow. A test recorded there
as taking `--slow` seconds or more (default 60) is left out and listed as NOT RUN; `--all-tests`
runs it too. CI runs every test.

This is not the full suite: a change can break a module that never names it. Run the full suite
(or tools/run_shards.py) before a release. `--list` prints the selection and runs nothing.
Exit status: non-zero when the validator or any selected module fails.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_shards  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
VALIDATE = [sys.executable, "-X", "utf8", "-I", "tools/validate.py"]
SLOW = 60.0

# Changed path (a file, or a folder ending in "/") -> test modules that cover it, from tests/README.md and the
# modules' own subjects. The search below adds every module that names the file; this table adds the ones that test
# a file without naming it, or a whole folder.
RELATED: dict[str, tuple[str, ...]] = {
    "hooks/approval.py": ("test_approval_hook", "test_shadow_comparison", "test_session_failures"),
    "hooks/phase_gate.py": ("test_phase_gate_hook", "test_gate_regressions", "test_gate_notes",
                            "test_shadow_comparison", "test_session_failures", "test_session_recovery"),
    "hooks/read_evidence.py": ("test_read_evidence",),
    "hooks/duplicate_skills.py": ("test_duplicate_skills_hook",),
    "hooks/hooks.json": ("test_package_contract", "test_cutover"),
    ".claude-plugin/": ("test_package_contract", "test_version_facts", "test_docs_consistency", "test_release"),
    "skills/workflow/scripts/offers.py": ("test_offers", "test_owner_questions"),
    "skills/workflow/scripts/record.py": ("test_record", "test_record_safety", "test_record_context"),
    "skills/workflow/scripts/settings.py": ("test_settings",),
    "skills/workflow/scripts/global_policy.py": ("test_global_policy",),
    "skills/workflow/scripts/baseline_state.py": ("test_baseline_state", "test_stop_and_baseline"),
    "skills/workflow/scripts/open_items.py": ("test_open_items",),
    "skills/workflow/flows/": ("test_flows",),
    "skills/workflow/WRITING.md": ("test_simple_english", "test_writing_mentions"),
    "skills/workflow-deliver/scripts/completion_check.py": ("test_completion_check",),
    "skills/interrogate/": ("test_interrogate_snapshot", "test_new_skills"),
    "skills/spar/": ("test_spar",),
    "skills/rule-maker/": ("test_rules", "test_rules_audit", "test_rules_stamp", "test_rules_pass",
                           "test_engineering_rules", "test_line_endings"),
    "skills/codebase-map/": ("test_reports", "test_flowcharts", "test_task_report", "test_screen_flow"),
    "skills/ui-design/": ("test_ui_design", "test_design_kit", "test_design_drift", "test_class_rules",
                          "test_kit_index"),
    "skills/verify-app/": ("test_verify_skills",),
    "skills/code-review/": ("test_new_skills",),
    "tools/validate.py": ("test_docs_consistency", "test_validate_budgets", "test_package", "test_new_skills"),
    "tools/verification_summary.py": ("test_docs_consistency",),
    "tools/build_release.py": ("test_release",),
    "tools/stage_candidate.py": ("test_stage_candidate",),
    "tools/measure_speed.py": ("test_measure_speed",),
    "tools/visual_regression.py": ("test_visual_regression",),
    "tools/create_fixture.py": ("test_fixtures",),
    "tools/quick_check.py": ("test_quick_check",),
    "tools/run_shards.py": ("test_quick_check",),
    "README.md": ("test_docs_consistency", "test_version_facts"),
    "CHANGELOG.md": ("test_docs_consistency", "test_cutover", "test_version_facts"),
    "UPGRADE.md": ("test_docs_consistency", "test_version_facts"),
    "VENDORED-SKILLS.md": ("test_docs_consistency", "test_owned_skills"),
    "VALIDATION.md": ("test_docs_consistency",),
}


def _git(args: list[str], root: Path) -> list[str]:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {done.stderr.strip()}")
    return [line for line in done.stdout.splitlines() if line.strip()]


def changed_files(root: Path, staged: bool = False) -> list[str]:
    if staged:
        return sorted(set(_git(["diff", "--cached", "--name-only"], root)))
    return sorted(set(_git(["diff", "--name-only", "HEAD"], root)
                      + _git(["ls-files", "--others", "--exclude-standard"], root)))


def _needles(path: str, names: dict[str, int]) -> list[re.Pattern]:
    """Patterns that show a test module refers to this changed file."""
    parts = path.split("/")
    name = parts[-1]
    unique = names.get(name, 0) <= 1
    edge = r"(?<![\w.-])"  # "a/hooks/approval.py" names hooks/approval.py; "xhooks/approval.py" does not
    # A shared name at the root ("README.md") must not match inside another path ("tests/README.md").
    needles = [(edge if "/" in path or unique else r"(?<![\w./-])") + re.escape(path) + r"(?![\w-])"]
    if unique:
        needles.append(edge + re.escape(name) + r"(?![\w-])")
    elif len(parts) > 1:
        needles.append(r"(?<![\w.-])" + re.escape("/".join(parts[-2:])) + r"(?![\w-])")
    stem = name[:-3] if name.endswith(".py") else ""
    if stem and not name.startswith("test_"):
        needles.append(rf"^\s*(?:from\s+[\w.]*\b{re.escape(stem)}\s+import|import\s+[\w.]*\b{re.escape(stem)}\b"
                       rf"|from\s+[\w.]+\s+import\s+(?:\(?[\w\s,]*\b){re.escape(stem)}\b)")
    return [re.compile(n, re.M) for n in needles]


def select(changed: list[str], root: Path, tracked: list[str] | None = None) -> dict[str, list[str]]:
    """Test module -> the reasons it was selected, for each changed path."""
    modules = run_shards.discover(root)
    sources = {m: (root / "tests" / f"{m}.py").read_text(encoding="utf-8", errors="replace") for m in modules}
    names: dict[str, int] = {}
    for path in tracked if tracked is not None else _git(["ls-files"], root):
        names[path.rsplit("/", 1)[-1]] = names.get(path.rsplit("/", 1)[-1], 0) + 1
    chosen: dict[str, list[str]] = {}

    def add(module: str, reason: str) -> None:
        if module in sources:
            chosen.setdefault(module, []).append(reason)

    for path in (p.replace("\\", "/") for p in changed):
        for key, related in RELATED.items():
            if path == key or (key.endswith("/") and path.startswith(key)):
                for module in related:
                    add(module, f"{path} (table)")
        if path.startswith("tests/") and path.count("/") == 1 and path.endswith(".py"):
            add(path[len("tests/"):-3], f"{path} (changed test)")
        needles = _needles(path, names)
        for module, source in sources.items():
            if f"tests/{module}.py" != path and any(n.search(source) for n in needles):
                add(module, f"{path} (named)")
    return dict(sorted(chosen.items()))


def slow_tests(root: Path, selection: dict[str, list[str]], over: float) -> frozenset[str]:
    """Selected modules' tests that tests/timings.json records as taking `over` seconds or more."""
    return frozenset(test_id for test_id, value in run_shards.load_test_timings(root).items()
                     if value >= over and test_id.split(".", 1)[0] in selection)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="*", help="changed files (default: git diff HEAD plus untracked)")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--staged", action="store_true", help="use the staged files (for a pre-commit hook)")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--list", action="store_true", help="print the selection and why; run nothing")
    parser.add_argument("--timeout", type=float, default=run_shards.DEFAULT_TIMEOUT, help="seconds per process")
    parser.add_argument("--slow", type=float, default=SLOW, help="leave out tests recorded this slow (seconds)")
    parser.add_argument("--all-tests", action="store_true", help="run the slow tests too")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    changed = args.files or changed_files(root, args.staged)
    selection = select(changed, root)
    seconds = run_shards.estimate(list(selection), run_shards.load_timings(root))
    slow = frozenset() if args.all_tests else slow_tests(root, selection, args.slow)
    if args.list:
        print(f"{len(changed)} changed file(s); always: tools/validate.py")
        for module, reasons in selection.items():
            print(f"{module} ~{seconds[module]:.0f} s: {'; '.join(sorted(set(reasons)))}")
        print(f"{len(selection)} test module(s) selected")
        for test_id in sorted(slow):
            print(f"NOT RUN (slow, --all-tests runs it): {test_id}")
        return 0
    if not changed:
        print("No changed files: running the validator only.")
    start = time.perf_counter()
    validator = subprocess.Popen(VALIDATE, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    units = run_shards.plan(list(selection), root, seconds, args.jobs, skip=slow)
    results = run_shards.run_units(units, root, args.jobs, args.timeout, run_shards.progress_line)
    out, _ = validator.communicate()
    validator_text = out.decode("utf-8", "replace")
    for result in results:
        if not result.ok:
            print(f"===== {result.unit.name} (exit {result.returncode}) =====")
            print(run_shards.demote(result.output).rstrip("\n"))
    print(f"===== validate.py (exit {validator.returncode}) =====")
    print(validator_text.rstrip("\n"))
    text = run_shards.summary(results, time.perf_counter() - start)[0] if results else "No test module selected.\n"
    print(text, end="")
    for test_id in sorted(slow):
        print(f"NOT RUN (slow, --all-tests runs it): {test_id}")
    failing = [r.unit.name for r in results if not r.ok] + (["tools/validate.py"] if validator.returncode else [])
    left_out = f", {len(slow)} slow test(s) not run" if slow else ""
    print(f"quick_check: {len(selection)} module(s) in {len(results)} process(es) and the validator in "
          f"{time.perf_counter() - start:.1f} s; " + (f"FAILED: {', '.join(failing)}" if failing else "all passed")
          + f" (not the full suite{left_out})")
    return 1 if failing else 0


if __name__ == "__main__":
    raise SystemExit(main())
