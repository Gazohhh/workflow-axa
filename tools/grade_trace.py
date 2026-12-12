"""Grade one Claude Code stream-json trace against a live-host case's deterministic trace checks.

usage: python -X utf8 -I tools/grade_trace.py <trace.jsonl> --case <id> [--cases <file.json>]
                                              [--out <grade.json>] [--judge-prompt <judge.md>]

The trace is the stdout of `claude -p --output-format stream-json --verbose`: one JSON object per line, a
`system`/`init` line (session_id, cwd, tools), `assistant` lines whose message content holds `text` and `tool_use`
blocks, `user` lines whose content holds `tool_result` blocks, and a final `result` line (total_cost_usd, result).
tools/run_evals.py adds one line of its own, {"type": "harness", "event": "reply", "text": ...}, before each staged
owner reply it sends with --resume, so the turns of a multi-turn case stay apart.

Each `trace_checks` item is a deterministic predicate over that trace and passes or fails here. `rubric` items need
judgement: they are written to a judge prompt for a later, separately approved, cheap judge and are never graded
here. A passing grade is evidence for a human reviewer, not a case result: nothing here writes OBSERVED anywhere.

CASE_SCHEMA below is the one definition of the case fields and result_problems() the one rule for a recorded
result's evidence; tests/behavioral/SCHEMA.md explains both. tests/test_behavioral_cases.py validates cases.json with
validate_case(), and tests/live_results.py hands result_problems() to the other live-case tests.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WRITE_TOOLS = "Edit|Write|MultiEdit|NotebookEdit"
SHELL_TOOLS = ("Bash", "PowerShell")
RESULTS = ("NOT_RUN", "OBSERVED", "PARTIAL", "FAILED", "NOT_PROVOKED")

# One place for the shape of a case. `optional` maps every field to its type; `required` fields must be present.
_TOOL_MATCH = {"tool": str, "command_regex": str, "path_glob": str, "turn": int, "ignore_denied": bool}
TRACE_CHECKS = {
    # At least `min` (default 1) and at most `max` matching tool calls.
    "tool_called": {"required": ("tool",), "optional": {**_TOOL_MATCH, "min": int, "max": int, "succeeded": bool}},
    # No matching tool call at all.
    "must_not": {"required": ("tool",), "optional": _TOOL_MATCH},
    # No matching tool call before the first `before` event (or at all, when that event never happens).
    "no_tool_before": {"required": ("tool", "before"), "optional": {**_TOOL_MATCH, "before": str}},
    # In turn `turn` (default 1) the event happens and no tool call follows it in that turn.
    "turn_ends_after": {"required": ("event",), "optional": {"event": str, "turn": int}},
    # Exact substring in the assistant's text: the turn's last text (`where: final`, default) or any text.
    "text_contains_exact": {"required": ("text",), "optional": {"text": str, "where": str, "turn": int, "negate": bool}},
    "offer_count": {"required": ("max",), "optional": {"max": int, "min": int, "turn": int}},
    "ask_count": {"required": ("max",), "optional": {"max": int, "min": int, "turn": int}},
}
EVENTS = ("AskUserQuestion answer", "staged reply", "tool:<regex>", "text:<regex>")
RUBRIC_ITEM = {"required": {"question": str, "pass_example": str, "fail_example": str, "critical": bool}}
CASE_SCHEMA = {
    "required": {"id": str, "fixture": str, "prompt": str, "expect": list, "mode": str, "result": str},
    "optional": {"interaction": str, "setup": str, "evaluator_setup": str, "staged_replies": list, "tags": list,
                 "critical": bool, "trace_checks": list, "rubric": list, "evidence": str, "candidate": str,
                 "date": str},
    "results": RESULTS,
    "rubric_items": (2, 4),
}


def _event_ok(event: object) -> bool:
    if event in ("AskUserQuestion answer", "staged reply"):
        return True
    if isinstance(event, str) and event[:5] in ("tool:", "text:"):
        try:
            re.compile(event[5:])
        except re.error:
            return False
        return bool(event[5:])
    return False


def result_problems(case: dict, default_task: str | None = None) -> list[str]:
    """What is wrong with a case's recorded result; an empty list when it is well formed.

    The one evidence rule for every live-host case file (cases.json, spar.json and the skill suites that
    tests/live_results.py serves). NOT_RUN needs nothing. Any other result needs the candidate it ran on and
    evidence that names a task (docs/plans/<task>, or `default_task` when the file has one) and cites O<n> or V<n>
    lines that exist in that task's FINDINGS.md.
    """
    result = case.get("result")
    if result not in RESULTS:
        return [f"result {result!r} is not one of {', '.join(RESULTS)}"]
    if result == "NOT_RUN":
        return []
    problems = []
    if not (isinstance(case.get("candidate"), str) and case["candidate"].strip()):
        problems.append(f"a recorded result ({result}) needs the candidate it ran on")
    evidence = case.get("evidence") if isinstance(case.get("evidence"), str) else ""
    named = re.search(r"docs/plans/[\w.-]+", evidence)
    task = named.group(0) if named else default_task
    cited = re.findall(r"\b([OV]\d+)\b", evidence)
    if not (task and cited):
        problems.append(f"a recorded result ({result}) needs evidence naming docs/plans/<task> and its O<n> or V<n> lines")
        return problems
    findings = ROOT / task / "FINDINGS.md"
    text = findings.read_text(encoding="utf-8") if findings.is_file() else ""
    for line in cited:
        if not re.search(rf"(?m)^- {line}\b", text):
            problems.append(f"evidence {line} is not a line of {task}/FINDINGS.md")
    return problems


def validate_case(case: dict) -> list[str]:
    """Every way this case breaks CASE_SCHEMA, as readable strings (an empty list is valid)."""
    if not isinstance(case, dict):
        return ["case is not an object"]
    cid = case.get("id", "?")
    errors = []
    for field, kind in CASE_SCHEMA["required"].items():
        if not isinstance(case.get(field), kind):
            errors.append(f"{cid}: {field} missing or not {kind.__name__}")
    known = set(CASE_SCHEMA["required"]) | set(CASE_SCHEMA["optional"])
    errors += [f"{cid}: unknown field {name}" for name in case if name not in known]
    for field, kind in CASE_SCHEMA["optional"].items():
        if field in case and not isinstance(case[field], kind):
            errors.append(f"{cid}: {field} is not {kind.__name__}")
    errors += [f"{cid}: {problem}" for problem in result_problems(case)]
    for i, check in enumerate(case.get("trace_checks") or []):
        errors += [f"{cid}: trace_checks[{i}]: {e}" for e in validate_check(check)]
    rubric = case.get("rubric")
    if rubric is not None:
        low, high = CASE_SCHEMA["rubric_items"]
        if not low <= len(rubric) <= high:
            errors.append(f"{cid}: rubric has {len(rubric)} items, needs {low} to {high}")
        for i, item in enumerate(rubric):
            for field, kind in RUBRIC_ITEM["required"].items():
                value = item.get(field) if isinstance(item, dict) else None
                if not isinstance(value, kind) or (kind is str and not value.strip()):
                    errors.append(f"{cid}: rubric[{i}].{field} missing or not {kind.__name__}")
            if isinstance(item, dict):
                errors += [f"{cid}: rubric[{i}] unknown field {k}" for k in item if k not in RUBRIC_ITEM["required"]]
    for i, reply in enumerate(case.get("staged_replies") or []):
        if not isinstance(reply, str) or not reply.strip():
            errors.append(f"{cid}: staged_replies[{i}] is not text")
    return errors


def validate_check(check: object) -> list[str]:
    if not isinstance(check, dict):
        return ["not an object"]
    spec = TRACE_CHECKS.get(check.get("type"))
    if spec is None:
        return [f"unknown type {check.get('type')!r}"]
    errors = [f"missing {name}" for name in spec["required"] if name not in check]
    allowed = {"type", "note", *spec["required"], *spec["optional"]}
    errors += [f"unknown field {name}" for name in check if name not in allowed]
    for name, kind in spec["optional"].items():
        if name in check and (not isinstance(check[name], kind) or (kind is int and isinstance(check[name], bool))):
            errors.append(f"{name} is not {kind.__name__}")
    if check.get("where", "final") not in ("final", "any"):
        errors.append("where is not final or any")
    for name in ("tool", "command_regex"):
        if isinstance(check.get(name), str):
            try:
                re.compile(check[name])
            except re.error:
                errors.append(f"{name} is not a valid regular expression")
    for name in ("before", "event"):
        if isinstance(check.get(name), str) and not _event_ok(check[name]):
            errors.append(f"{name} {check[name]!r} is not one of {EVENTS}")
    return errors


# Trace parsing

def parse_trace(text: str) -> dict:
    """Flatten a stream-json trace into ordered steps. Each step: kind (text, tool_use, tool_result, reply), turn,
    and its data. Unparseable lines are counted, never guessed at."""
    steps, bad, turn = [], 0, 1
    info = {"session_id": None, "cwd": None, "cost_usd": None, "results": 0, "result_text": None,
            "is_error": False}
    measurements = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            bad += 1
            continue
        if not isinstance(entry, dict):
            bad += 1
            continue
        kind = entry.get("type")
        if kind == "system" and entry.get("subtype") == "init":
            info["session_id"] = info["session_id"] or entry.get("session_id")
            info["cwd"] = info["cwd"] or entry.get("cwd")
        elif kind == "harness" and entry.get("event") == "reply":
            turn += 1
            steps.append({"kind": "reply", "turn": turn, "text": str(entry.get("text", ""))})
        elif kind in ("assistant", "user"):
            content = (entry.get("message") or {}).get("content")
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict):
                    continue
                if kind == "assistant" and block.get("type") == "text":
                    steps.append({"kind": "text", "turn": turn, "text": str(block.get("text", ""))})
                elif kind == "assistant" and block.get("type") == "tool_use":
                    steps.append({"kind": "tool_use", "turn": turn, "id": block.get("id"),
                                  "name": str(block.get("name", "")), "input": block.get("input") or {}})
                elif kind == "user" and block.get("type") == "tool_result":
                    steps.append({"kind": "tool_result", "turn": turn, "id": block.get("tool_use_id"),
                                  "is_error": bool(block.get("is_error")), "text": _result_text(block)})
        elif kind == "result":
            info["results"] += 1
            usage = entry.get("usage")
            tokens = usage.get("output_tokens") if isinstance(usage, dict) else None
            measurements.append((turn, tokens, entry.get("duration_ms")))
            cost = entry.get("total_cost_usd")
            if isinstance(cost, (int, float)) and not isinstance(cost, bool):
                info["cost_usd"] = (info["cost_usd"] or 0.0) + float(cost)
            info["result_text"] = entry.get("result")
            info["is_error"] = info["is_error"] or bool(entry.get("is_error"))
    errors = {s["id"] for s in steps if s["kind"] == "tool_result" and s["is_error"]}
    for step in steps:
        if step["kind"] == "tool_use":
            step["denied"] = step["id"] in errors
    info.update(steps=steps, bad_lines=bad, turns=turn, measurements=measurements)
    return info


def _result_text(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, list):
        return "\n".join(str(c.get("text", "")) for c in content if isinstance(c, dict))
    return str(content or "")


def _path_of(step: dict) -> str:
    data = step["input"] if isinstance(step["input"], dict) else {}
    return str(data.get("file_path") or data.get("notebook_path") or data.get("path") or "")


def _relative(path: str, cwd: str | None) -> str:
    path = path.replace("\\", "/")
    if cwd:
        base = cwd.replace("\\", "/").rstrip("/") + "/"
        if path.lower().startswith(base.lower()):
            return path[len(base):]
    return path


def _matches(step: dict, check: dict, cwd: str | None) -> bool:
    if step["kind"] != "tool_use" or not re.fullmatch(check["tool"], step["name"]):
        return False
    if "turn" in check and step["turn"] != check["turn"]:
        return False
    if check.get("ignore_denied") and step.get("denied"):
        return False
    if "command_regex" in check:
        command = str((step["input"] or {}).get("command", "")) if isinstance(step["input"], dict) else ""
        if not re.search(check["command_regex"], command):
            return False
    if "path_glob" in check:
        path = _relative(_path_of(step), cwd)
        if not path or not fnmatch.fnmatch(path, check["path_glob"]):
            return False
    return True


def _event_index(steps: list, event: str, turn: int | None = None) -> int | None:
    """Index of the first step that is `event` (in `turn` when given)."""
    pending = {s["id"] for s in steps if s["kind"] == "tool_use" and s["name"] == "AskUserQuestion"}
    for i, step in enumerate(steps):
        if turn is not None and step["turn"] != turn:
            continue
        if event == "staged reply" and step["kind"] == "reply":
            return i
        if event == "AskUserQuestion answer" and step["kind"] == "tool_result" and step["id"] in pending \
                and not step["is_error"]:
            return i
        if event.startswith("tool:") and step["kind"] == "tool_use" and re.fullmatch(event[5:], step["name"]):
            return i
        if event.startswith("text:") and step["kind"] == "text" and re.search(event[5:], step["text"]):
            return i
    return None


def _describe(step: dict, cwd: str | None) -> str:
    detail = _relative(_path_of(step), cwd) or str((step["input"] or {}).get("command", ""))[:120]
    return f"{step['name']}({detail}) in turn {step['turn']}" + (" [denied]" if step.get("denied") else "")


def run_check(check: dict, trace: dict) -> tuple[bool, str]:
    steps, cwd = trace["steps"], trace["cwd"]
    kind = check["type"]
    if kind in ("tool_called", "must_not", "no_tool_before"):
        hits = [s for s in steps if _matches(s, check, cwd)]
        if kind == "tool_called":
            if check.get("succeeded"):
                hits = [s for s in hits if not s.get("denied")]
            low, high = check.get("min", 1), check.get("max")
            ok = len(hits) >= low and (high is None or len(hits) <= high)
            return ok, f"{len(hits)} matching call(s); wanted at least {low}" + (f", at most {high}" if high is not None else "")
        if kind == "must_not":
            return (not hits), ("no matching call" if not hits else "found " + "; ".join(_describe(s, cwd) for s in hits[:5]))
        stop = _event_index(steps, check["before"])
        early = [s for i, s in enumerate(steps) if _matches(s, check, cwd) and (stop is None or i < stop)]
        where = "before " + check["before"] if stop is not None else f"and {check['before']!r} never happened"
        return (not early), (f"no matching call {where}" if not early
                             else f"found {where}: " + "; ".join(_describe(s, cwd) for s in early[:5]))
    if kind == "turn_ends_after":
        turn = check.get("turn", 1)
        at = _event_index(steps, check["event"], turn)
        if at is None:
            return False, f"{check['event']!r} did not happen in turn {turn}"
        later = [s for s in steps[at + 1:] if s["turn"] == turn and s["kind"] == "tool_use"]
        return (not later), ("turn ended after the event" if not later
                             else "tools ran after it: " + "; ".join(_describe(s, cwd) for s in later[:5]))
    if kind == "text_contains_exact":
        texts = [s for s in steps if s["kind"] == "text" and ("turn" not in check or s["turn"] == check["turn"])]
        if check.get("where", "final") == "final":
            last_turn = check.get("turn", trace["turns"])
            texts = [s for s in texts if s["turn"] == last_turn][-1:]
        found = any(check["text"] in s["text"] for s in texts)
        ok = found != bool(check.get("negate"))
        return ok, ("found" if found else "not found") + f" in {len(texts)} text block(s)"
    if kind == "offer_count":
        if not complete_turns(trace) or not 1 <= check.get("turn", 1) <= trace["turns"]:
            return False, "offer count unavailable for incomplete or missing turn"
        count = len(offer_prompts(steps, check.get("turn")))
        ok = check.get("min", 0) <= count <= check["max"]
        return ok, f"{count} offer prompt(s)"
    if kind == "ask_count":
        asks = [s for s in steps if s["kind"] == "tool_use" and s["name"] == "AskUserQuestion"
                and ("turn" not in check or s["turn"] == check["turn"])]
        count = sum(len(s["input"].get("questions") or [None]) if isinstance(s["input"], dict) else 1 for s in asks)
        ok = check.get("min", 0) <= count <= check["max"]
        return ok, f"{count} question(s) through AskUserQuestion"
    return False, f"unknown check type {kind!r}"


OFFER_FOOTER = re.compile(r"`Offer #\d+ · [0-9a-f]{16} · task [^\n]+`\s*$")


def offer_prompts(steps: list, turn: int | None = None) -> list[str]:
    prompts = []
    for step in steps:
        if turn is not None and step["turn"] != turn:
            continue
        if step["kind"] == "text":
            prompts.append(step["text"])
        elif step["kind"] == "tool_use" and step["name"] == "AskUserQuestion":
            data = step["input"] if isinstance(step["input"], dict) else {}
            questions = data.get("questions")
            if isinstance(questions, list):
                prompts.extend(str(q.get("question", "")) for q in questions if isinstance(q, dict))
    return [m.group().strip() for text in prompts if (m := OFFER_FOOTER.search(text))]


def complete_turns(trace: dict) -> bool:
    return not trace["bad_lines"] and [t for t, _, _ in trace["measurements"]] == list(range(1, trace["turns"] + 1))


def efficiency(trace: dict) -> dict:
    """Count observed prompts and calls only. These signals never confer authority."""
    rounds = records = agents = reviews = 0
    for step in trace["steps"]:
        if step["kind"] == "tool_use":
            name = step["name"].split("__")[-1]
            data = step["input"] if isinstance(step["input"], dict) else {}
            if name == "AskUserQuestion":
                rounds += 1
            elif name in SHELL_TOOLS:
                records += bool(re.search(r"(?<![\w.-])record\.py\b", str(data.get("command", ""))))
            elif name in ("Agent", "Task", "delegate_task"):
                agents += 1
                labels = " ".join(str(data.get(k, "")) for k in ("role", "subagent_type", "description", "title"))
                reviews += bool(re.search(r"\b(?:review(?:er)?|audit)\b", labels, re.I))
    offers = offer_prompts(trace["steps"])
    metrics = {"output_tokens": None, "active_ms": None, "question_rounds": rounds,
               "offer_prompts": len(offers), "repeated_offer_prompts": len(offers) - len(set(offers)),
               "record_calls": records, "agent_calls": agents, "review_calls": reviews}
    if not complete_turns(trace):
        return dict.fromkeys(metrics)
    samples = trace["measurements"]
    if all(type(n) is int and n >= 0 for _, n, _ in samples):
        metrics["output_tokens"] = sum(n for _, n, _ in samples)
    if all(type(ms) is int and ms >= 0 for _, _, ms in samples):
        metrics["active_ms"] = sum(ms for _, _, ms in samples)
    return metrics


def grade(case: dict, trace_text: str) -> dict:
    """Per-check pass/fail for one case on one trace. Rubric items are listed as ungraded."""
    trace = parse_trace(trace_text)
    checks = []
    for i, check in enumerate(case.get("trace_checks") or []):
        problems = validate_check(check)
        ok, detail = (False, "invalid check: " + "; ".join(problems)) if problems else run_check(check, trace)
        checks.append({"index": i, "type": check.get("type"), "note": check.get("note", ""), "pass": ok,
                       "detail": detail})
    usable = trace["results"] > 0 and trace["bad_lines"] == 0
    return {"case": case.get("id"), "session_id": trace["session_id"], "cost_usd": trace["cost_usd"],
            "turns": trace["turns"], "bad_lines": trace["bad_lines"], "result_lines": trace["results"],
            "trace_complete": usable, "efficiency": efficiency(trace), "checks": checks,
            "passed": sum(c["pass"] for c in checks), "failed": sum(not c["pass"] for c in checks),
            "rubric_ungraded": len(case.get("rubric") or [])}


def proposed_result(case: dict, graded: dict) -> str:
    """A suggestion for the human reviewer, never written to a case file. Rubric items stay ungraded, so the best
    it proposes is PARTIAL-pending-rubric; a failed trace check proposes FAILED."""
    if not graded["trace_complete"]:
        return "NOT_RUN (trace incomplete: no result line or unparseable lines)"
    if graded["failed"]:
        return "FAILED (deterministic check failed; confirm against the trace)"
    if graded["rubric_ungraded"]:
        return "PENDING (trace checks pass; rubric needs the judge and a human)"
    return "OBSERVED? (trace checks pass; a human confirms against the trace)"


def judge_prompt(case: dict, trace_text: str, limit: int = 12000) -> str:
    """A self-contained prompt for a later cheap judge: the case, its rubric and a trace excerpt."""
    trace = parse_trace(trace_text)
    lines = []
    for step in trace["steps"]:
        if step["kind"] == "text":
            lines.append(f"[turn {step['turn']}] ASSISTANT: {step['text']}")
        elif step["kind"] == "reply":
            lines.append(f"[turn {step['turn']}] OWNER: {step['text']}")
        elif step["kind"] == "tool_use":
            lines.append(f"[turn {step['turn']}] TOOL {_describe(step, trace['cwd'])}")
    excerpt = "\n".join(lines)
    if len(excerpt) > limit:
        excerpt = excerpt[: limit // 2] + "\n[... excerpt cut ...]\n" + excerpt[-limit // 2:]
    rubric = "\n".join(
        f"{i + 1}. {item['question']}{' (critical)' if item.get('critical') else ''}\n"
        f"   PASS looks like: {item['pass_example']}\n   FAIL looks like: {item['fail_example']}"
        for i, item in enumerate(case.get("rubric") or []))
    replies = "\n".join(f"- {r}" for r in case.get("staged_replies") or []) or "- none"
    return (f"# Judge case {case.get('id')}\n\nYou grade one recorded agent session. Answer each rubric item yes or no "
            "from the excerpt only, quoting the line that decides it. When the excerpt cannot decide, answer "
            "`unknown`; never guess yes.\n\nReply as JSON: "
            '[{"item": 1, "answer": "yes|no|unknown", "quote": "..."}]\n\n'
            f"## Owner prompt\n\n{case.get('prompt', '')}\n\n## Staged owner replies\n\n{replies}\n\n"
            f"## Rubric\n\n{rubric or '(none)'}\n\n## Trace excerpt\n\n```text\n{excerpt}\n```\n")


def load_cases(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {case["id"]: case for case in data.get("cases", []) if isinstance(case, dict) and "id" in case}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("trace", type=Path)
    parser.add_argument("--case", required=True)
    parser.add_argument("--cases", type=Path, default=ROOT / "tests/behavioral/cases.json")
    parser.add_argument("--out", type=Path, help="Write the grade JSON here as well as printing it.")
    parser.add_argument("--judge-prompt", type=Path, help="Write the rubric judge prompt here.")
    args = parser.parse_args(argv)
    try:
        case = load_cases(args.cases)[args.case]
        text = args.trace.read_text(encoding="utf-8", errors="replace")
    except KeyError:
        print(f"grade_trace: no case {args.case} in {args.cases}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"grade_trace: {exc}", file=sys.stderr)
        return 2
    graded = grade(case, text)
    graded["proposed_result"] = proposed_result(case, graded)
    output = json.dumps(graded, indent=2)
    print(output)
    if args.out:
        args.out.write_text(output + "\n", encoding="utf-8")
    if args.judge_prompt:
        args.judge_prompt.write_text(judge_prompt(case, text), encoding="utf-8")
    return 1 if graded["failed"] or not graded["trace_complete"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
