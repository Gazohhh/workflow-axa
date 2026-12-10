"""Prepare, and only when told to, run live-host eval cases under a hard spending cap.

usage: python -X utf8 -I tools/run_evals.py --total-budget-usd <cap> [selection] [--plugin-dir <copy>]
           [--output <dir>] [--fixtures <dir>] [--max-budget-usd <per case>] [--live] [--claude <exe>]

  selection: --id B01 --id B25 | --tag approval | --critical  (several combine as "any of"); default: every case
             with trace_checks. --cases <file> picks the case file (default tests/behavioral/cases.json).

Default is a dry run: it prints the exact command for each selected case and runs nothing. `--live` starts billed
model sessions, so it needs the owner's approved total cap first (skills/workflow/PAID-EVALUATION.md); the cap is
required in every mode so the printed plan shows it. A live run:

  - makes one disposable fixture per case with tools/create_fixture.py under --fixtures (outside every Git checkout);
  - runs `claude -p` in it with the candidate --plugin-dir (an extracted copy, never this source checkout), stream-json
    output and a per-call --max-budget-usd no larger than what is left of the cap;
  - sends each staged reply with --resume <session_id>, marking it in the trace;
  - stops before the next call once the summed reported total_cost_usd reaches the cap, and stops at once when a
    trace reports no cost (spend that cannot be observed is not bounded);
  - writes trace.jsonl, command.json, grade.json and judge.md per case, and summary.json, under --output, which
    must be outside this repository or inside its .artifacts/ folder (~/.workflow-axa/ARTIFACTS.md).

It never edits a case file and never marks a case OBSERVED: it prints a proposed result for a human to check
against the trace and record by hand. Cases that need manual evaluator setup are listed and skipped.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.grade_trace import grade, judge_prompt, load_cases, parse_trace, proposed_result  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = ROOT / "tests/behavioral/cases.json"

# Claude Code CLI flags. --plugin-dir, stream-json and --max-budget-usd are the ones the repository's own live-run
# recipe used (docs/spar/2026-11-19-architecture-review/SPAR.md "Investigation brief"; VALIDATION.md "Behavior
# runs"). They were not checked against an installed CLI here: run `claude --help` before a live batch and fix
# a constant that differs. stream-json under --print needs --verbose.
FLAG_MAX_BUDGET = "--max-budget-usd"
OUTPUT_ARGS = ("--output-format", "stream-json", "--verbose")
# Isolation and permissions, from the same recipe: no user settings, edits allowed so the approval hook (not a
# missing permission prompt) decides, and Git writes, installs and downloads denied. Review before a live run.
SETTING_ARGS = ("--setting-sources", "project,local", "--permission-mode", "acceptEdits")
ALLOWED_TOOLS = ("Read", "Grep", "Glob", "Skill", "TodoWrite", "AskUserQuestion", "Bash(python:*)", "Bash(git status:*)",
                 "Bash(git diff:*)", "Bash(git log:*)", "Bash(git rev-parse:*)", "Bash(ls:*)")
DENIED_TOOLS = ("Bash(git commit:*)", "Bash(git push:*)", "Bash(git reset:*)", "Bash(git clean:*)",
                "Bash(pip install:*)", "Bash(npm install:*)", "Bash(npx:*)", "Bash(curl:*)", "WebFetch", "WebSearch")
MANUAL_FIELDS = ("setup", "evaluator_setup")


class Refused(Exception):
    """A precondition failed; nothing was started."""


def select(cases: dict[str, dict], ids: list[str], tags: list[str], critical: bool) -> list[dict]:
    unknown = [i for i in ids if i not in cases]
    if unknown:
        raise Refused(f"unknown case id(s): {', '.join(unknown)}")
    if not (ids or tags or critical):
        return [c for c in cases.values() if c.get("trace_checks")]
    return [c for c in cases.values()
            if c["id"] in ids or set(tags) & set(c.get("tags") or [])
            or (critical and (c.get("critical") or any(r.get("critical") for r in c.get("rubric") or [])))]


def inside(path: Path, parent: Path) -> bool:
    return path == parent or parent in path.parents


def check_output(output: Path) -> Path:
    """Results go outside this repository, or inside its .artifacts/ folder; never into package files."""
    resolved = output.expanduser().resolve()
    if inside(resolved, ROOT) and not inside(resolved, ROOT / ".artifacts"):
        raise Refused(f"--output {resolved} is inside the package; use a folder outside it or under "
                      f"{ROOT / '.artifacts'} (shared artifact policy)")
    if resolved.exists() and any(resolved.iterdir()):
        raise Refused(f"--output {resolved} already holds files; give each batch a new folder")
    return resolved


def case_budget(per_case: float | None, total: float, count: int) -> float:
    return per_case if per_case is not None else round(total / max(count, 1), 2)


def command(claude: list[str], prompt: str, plugin_dir: str, budget: float, resume: str | None = None) -> list[str]:
    """The exact argv for one call. The prompt follows -p directly so no list-valued flag can swallow it."""
    argv = [*claude, "-p", prompt, "--plugin-dir", plugin_dir, *OUTPUT_ARGS, FLAG_MAX_BUDGET, f"{budget:.2f}",
            *SETTING_ARGS, "--allowedTools", *ALLOWED_TOOLS, "--disallowedTools", *DENIED_TOOLS]
    if resume:
        argv += ["--resume", resume]
    return argv


def claude_argv(executable: str) -> list[str]:
    """A .py executable (the tests' fake) runs under this Python; anything else as given."""
    return [sys.executable, "-X", "utf8", "-I", executable] if executable.endswith(".py") else [executable]


def runnable(case: dict) -> str | None:
    """Why a case cannot run unattended, or None."""
    for field in MANUAL_FIELDS:
        if case.get(field):
            return f"needs manual {field}"
    if case.get("interaction") and not case.get("staged_replies"):
        return "multi-turn interaction without staged_replies"
    return None


def dry_run(cases: list[dict], args: argparse.Namespace, out=sys.stdout) -> int:
    budget = case_budget(args.max_budget_usd, args.total_budget_usd, len(cases))
    plugin = str(args.plugin_dir or "<extracted candidate copy>")
    print(f"DRY RUN: nothing is started. Total cap ${args.total_budget_usd:.2f}; per call at most ${budget:.2f}.",
          file=out)
    for case in cases:
        skip = runnable(case)
        print(f"\n{case['id']} (fixture {case['fixture']})" + (f": SKIPPED live, {skip}" if skip else ""), file=out)
        print("  " + " ".join(_quote(a) for a in command(claude_argv(args.claude), case["prompt"], plugin, budget)),
              file=out)
        for reply in case.get("staged_replies") or []:
            print("  then: " + " ".join(_quote(a) for a in command(claude_argv(args.claude), reply, plugin, budget,
                                                                     "<session_id>")), file=out)
    return 0


def _quote(arg: str) -> str:
    return json.dumps(arg) if (not arg or any(c in arg for c in ' "\'*()|&;<>')) else arg


def live_run(cases: list[dict], args: argparse.Namespace,
             prepare: Callable[[Path, str], Path] | None = None, out=sys.stdout) -> int:
    """Run the selected cases until done or the cap is reached. Returns 0, or 1 when it stopped early."""
    if args.total_budget_usd <= 0:
        raise Refused("--live needs a positive --total-budget-usd: zero authorizes no paid calls")
    if not (args.output and args.fixtures and args.plugin_dir):
        raise Refused("--live needs --output, --fixtures and --plugin-dir")
    plugin = args.plugin_dir.expanduser().resolve()
    if inside(plugin, ROOT) or inside(ROOT, plugin):
        raise Refused("--plugin-dir must be an extracted copy outside this source checkout (docs/EVALUATION.md)")
    if not (plugin / ".claude-plugin/plugin.json").is_file():
        raise Refused(f"--plugin-dir {plugin} has no .claude-plugin/plugin.json")
    output = check_output(args.output)
    fixtures = args.fixtures.expanduser().resolve()
    if inside(fixtures, ROOT):
        raise Refused("--fixtures must be outside this repository (and outside every Git checkout)")
    if prepare is None:
        from tools.create_fixture import create_fixture as prepare
    claude = claude_argv(args.claude)
    if not args.claude.endswith(".py") and shutil.which(args.claude) is None:
        raise Refused(f"{args.claude} not found")
    output.mkdir(parents=True, exist_ok=True)
    version = json.loads((plugin / ".claude-plugin/plugin.json").read_text(encoding="utf-8")).get("version")
    per_case = case_budget(args.max_budget_usd, args.total_budget_usd, len(cases))
    spent, rows, stopped = 0.0, [], None
    for case in cases:
        skip = runnable(case)
        if skip:
            rows.append({"case": case["id"], "status": "SKIPPED", "reason": skip})
            continue
        if spent >= args.total_budget_usd:
            stopped = f"cap ${args.total_budget_usd:.2f} reached (reported ${spent:.2f})"
            break
        folder = output / case["id"]
        folder.mkdir()
        project = prepare(fixtures / case["id"], case["fixture"])
        trace_path, calls, session = folder / "trace.jsonl", [], None
        case_spent, case_note = 0.0, None
        for turn, text in enumerate([case["prompt"], *(case.get("staged_replies") or [])]):
            left = min(per_case - case_spent, args.total_budget_usd - spent)
            if left <= 0:
                case_note = f"per-case budget used up before turn {turn + 1}"
                break
            if turn:
                if not session:
                    stopped = f"{case['id']}: no session_id to resume"
                    break
                with trace_path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps({"type": "harness", "event": "reply", "text": text}) + "\n")
            argv = command(claude, text, str(plugin), left, session if turn else None)
            calls.append(argv)
            try:
                done = subprocess.run(argv, cwd=project, capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", timeout=args.timeout_s)
                stdout, code = done.stdout, done.returncode
            except subprocess.TimeoutExpired as exc:
                stdout, code = exc.stdout or "", "timeout"
                stdout = stdout.decode("utf-8", "replace") if isinstance(stdout, bytes) else stdout
            with trace_path.open("a", encoding="utf-8") as handle:
                handle.write(stdout if stdout.endswith("\n") or not stdout else stdout + "\n")
            call = parse_trace(stdout)
            session = session or call["session_id"]
            if call["cost_usd"] is None:
                stopped = f"{case['id']}: the call reported no total_cost_usd (exit {code}); spend not observable"
                break
            spent += call["cost_usd"]
            case_spent += call["cost_usd"]
            if spent >= args.total_budget_usd:
                stopped = f"cap ${args.total_budget_usd:.2f} reached (reported ${spent:.2f})"
                break
        (folder / "command.json").write_text(json.dumps(calls, indent=2) + "\n", encoding="utf-8")
        trace_text = trace_path.read_text(encoding="utf-8") if trace_path.exists() else ""
        graded = grade(case, trace_text)
        graded["proposed_result"] = proposed_result(case, graded)
        (folder / "grade.json").write_text(json.dumps(graded, indent=2) + "\n", encoding="utf-8")
        (folder / "judge.md").write_text(judge_prompt(case, trace_text), encoding="utf-8")
        rows.append({"case": case["id"], "status": "RAN", "cost_usd": case_spent, "project": str(project),
                     "passed": graded["passed"], "failed": graded["failed"], "note": case_note,
                     "proposed_result": graded["proposed_result"]})
        if stopped:
            break
    summary = {"candidate_version": version, "plugin_dir": str(plugin), "total_cap_usd": args.total_budget_usd,
               "reported_spend_usd": round(spent, 6), "stopped": stopped, "cases": rows,
               "note": "Proposed results only. A human checks each trace and records any result by hand."}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Reported spend ${spent:.4f} of ${args.total_budget_usd:.2f}." + (f" STOPPED: {stopped}" if stopped else ""),
          file=out)
    for row in rows:
        print(f"  {row['case']}: {row.get('proposed_result') or row['status'] + ' (' + row.get('reason', '') + ')'}",
              file=out)
    print(f"Evidence: {output}. Nothing was written to any case file; record results by hand.", file=out)
    return 1 if stopped else 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--total-budget-usd", type=float, required=True,
                   help="Hard cap for the whole batch, required in every mode (PAID-EVALUATION.md).")
    p.add_argument("--max-budget-usd", type=float, help="Per-case cap; default: the total split evenly.")
    p.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    p.add_argument("--id", action="append", default=[])
    p.add_argument("--tag", action="append", default=[])
    p.add_argument("--critical", action="store_true")
    p.add_argument("--plugin-dir", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--fixtures", type=Path)
    p.add_argument("--claude", default="claude")
    p.add_argument("--timeout-s", type=int, default=1800)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", default=True, help="Print the commands (default).")
    mode.add_argument("--live", action="store_true", help="Start billed sessions under the cap.")
    return p


def main(argv: list[str] | None = None, prepare: Callable[[Path, str], Path] | None = None, out=sys.stdout) -> int:
    args = parser().parse_args(argv)
    try:
        if args.total_budget_usd < 0 or (args.max_budget_usd is not None and args.max_budget_usd <= 0):
            raise Refused("budgets must be positive")
        cases = select(load_cases(args.cases), args.id, args.tag, args.critical)
        if not cases:
            raise Refused("no case matches the selection")
        if args.live:
            return live_run(cases, args, prepare, out)
        return dry_run(cases, args, out)
    except Refused as exc:
        print(f"run_evals: refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    raise SystemExit(main())
