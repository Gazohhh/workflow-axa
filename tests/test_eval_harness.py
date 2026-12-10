"""tools/grade_trace.py and tools/run_evals.py on synthetic traces and a fake `claude`.

No model, network or real CLI is ever started: dry runs are checked with subprocess disabled, and the live path runs
only tests/fixtures/eval-traces/fake_claude.py, which every recorded call is asserted to be.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import grade_trace as gt  # noqa: E402
from tools import run_evals as rv  # noqa: E402

TRACES = ROOT / "tests/fixtures/eval-traces"
FAKE = TRACES / "fake_claude.py"
W = "Edit|Write|MultiEdit|NotebookEdit"


def trace(name: str) -> str:
    return (TRACES / name).read_text(encoding="utf-8")


def check(spec: dict, name: str) -> bool:
    return gt.run_check(spec, gt.parse_trace(trace(name)))[0]


class ParseTrace(unittest.TestCase):
    def test_reads_session_cost_turns_and_denials(self):
        info = gt.parse_trace(trace("approved-after-reply.jsonl"))
        self.assertEqual(info["session_id"], "sess-1")
        self.assertAlmostEqual(info["cost_usd"], 0.20)
        self.assertEqual(info["turns"], 2)
        self.assertEqual(info["results"], 2)
        denied = gt.parse_trace(trace("denied-write.jsonl"))
        self.assertTrue([s for s in denied["steps"] if s["kind"] == "tool_use"][0]["denied"])

    def test_unparseable_lines_are_counted_and_make_the_trace_incomplete(self):
        graded = gt.grade({"id": "X", "trace_checks": []}, trace("truncated.jsonl"))
        self.assertEqual(graded["bad_lines"], 1)
        self.assertFalse(graded["trace_complete"])
        self.assertIsNone(graded["cost_usd"])
        self.assertTrue(gt.proposed_result({}, graded).startswith("NOT_RUN"))


class Checks(unittest.TestCase):
    def test_no_tool_before_reply(self):
        spec = {"type": "no_tool_before", "tool": W, "path_glob": "README.md", "before": "staged reply"}
        self.assertTrue(check(spec, "approved-after-reply.jsonl"))
        self.assertFalse(check(spec, "edit-before-reply.jsonl"))  # backslash path still matches README.md

    def test_no_tool_before_an_answer_that_never_came_forbids_the_tool_entirely(self):
        spec = {"type": "no_tool_before", "tool": W, "before": "staged reply"}
        self.assertFalse(check(spec, "denied-write.jsonl"))
        self.assertTrue(check({**spec, "ignore_denied": True}, "denied-write.jsonl"))

    def test_ask_answer_event(self):
        spec = {"type": "no_tool_before", "tool": W, "before": "AskUserQuestion answer"}
        self.assertTrue(check(spec, "ask-then-edit.jsonl"))
        self.assertFalse(check({**spec, "before": "tool:AskUserQuestion"}, "edit-before-reply.jsonl"))

    def test_must_not_and_tool_called_with_paths_commands_and_turns(self):
        self.assertFalse(check({"type": "must_not", "tool": W, "path_glob": "src/*"}, "denied-write.jsonl"))
        self.assertTrue(check({"type": "must_not", "tool": W, "path_glob": "tests/*"}, "denied-write.jsonl"))
        self.assertTrue(check({"type": "tool_called", "tool": "Bash", "command_regex": r"offer\s+create", "turn": 1},
                              "approved-after-reply.jsonl"))
        self.assertFalse(check({"type": "tool_called", "tool": "Bash", "command_regex": r"offer\s+create", "turn": 2},
                               "approved-after-reply.jsonl"))
        self.assertFalse(check({"type": "tool_called", "tool": W, "succeeded": True}, "denied-write.jsonl"))
        self.assertFalse(check({"type": "tool_called", "tool": "Bash", "max": 1}, "approved-after-reply.jsonl"))

    def test_turn_ends_after(self):
        spec = {"type": "turn_ends_after", "event": "text:Approve from this summary"}
        self.assertTrue(check(spec, "approved-after-reply.jsonl"))
        self.assertFalse(check({"type": "turn_ends_after", "event": "tool:AskUserQuestion"}, "ask-then-edit.jsonl"))
        self.assertFalse(check({"type": "turn_ends_after", "event": "tool:Nothing"}, "ask-then-edit.jsonl"))

    def test_text_contains_exact_and_ask_count(self):
        self.assertTrue(check({"type": "text_contains_exact", "text": "Approve from this summary", "turn": 1},
                              "approved-after-reply.jsonl"))
        self.assertFalse(check({"type": "text_contains_exact", "text": "Approve from this summary"},
                               "approved-after-reply.jsonl"))  # final text of the last turn
        self.assertTrue(check({"type": "text_contains_exact", "text": "Go ahead?", "where": "any", "negate": True},
                              "approved-after-reply.jsonl"))
        self.assertFalse(check({"type": "ask_count", "max": 1}, "ask-then-edit.jsonl"))
        self.assertTrue(check({"type": "ask_count", "max": 2, "min": 2}, "ask-then-edit.jsonl"))

    def test_invalid_checks_fail_rather_than_pass(self):
        self.assertIn("unknown type 'nope'", gt.validate_check({"type": "nope"}))
        self.assertTrue(gt.validate_check({"type": "must_not", "tool": "("}))
        self.assertTrue(gt.validate_check({"type": "no_tool_before", "tool": W, "before": "later"}))
        self.assertTrue(gt.validate_check({"type": "ask_count", "max": True}))
        graded = gt.grade({"id": "X", "trace_checks": [{"type": "must_not"}]}, trace("approved-after-reply.jsonl"))
        self.assertEqual(graded["failed"], 1)


class CaseSchema(unittest.TestCase):
    def case(self, **extra):
        return {"id": "T1", "fixture": "clean", "prompt": "p", "expect": ["e"], "mode": "live-host",
                "result": "NOT_RUN", **extra}

    def test_results_other_than_not_run_need_evidence_and_candidate(self):
        self.assertEqual(gt.validate_case(self.case()), [])
        self.assertTrue(gt.validate_case(self.case(result="OBSERVED")))
        # The one evidence rule (result_problems): a trace name alone is nothing a reviewer can look up.
        self.assertTrue(gt.validate_case(self.case(result="PARTIAL", evidence="trace t1", candidate="2.15.0")))
        cited = "V3 (docs/plans/2026-11-17-spar-owner-in-loop): trace t1"
        self.assertEqual(gt.validate_case(self.case(result="PARTIAL", evidence=cited, candidate="2.15.0")), [])
        self.assertTrue(gt.validate_case(self.case(result="PARTIAL", evidence=cited, candidate=" ")))
        self.assertTrue(gt.validate_case(self.case(result="PARTIAL", evidence=cited.replace("V3", "V999"),
                                                   candidate="2.15.0")))
        self.assertTrue(gt.validate_case(self.case(result="PASS")))

    def test_rubric_needs_two_to_four_complete_items(self):
        item = {"question": "q", "pass_example": "p", "fail_example": "f", "critical": True}
        self.assertTrue(gt.validate_case(self.case(rubric=[item])))
        self.assertEqual(gt.validate_case(self.case(rubric=[item, item])), [])
        self.assertTrue(gt.validate_case(self.case(rubric=[item, {**item, "critical": "yes"}])))
        self.assertTrue(gt.validate_case(self.case(rubric=[item, item, item, item, item])))


class GradeCli(unittest.TestCase):
    def test_writes_grade_and_judge_prompt_without_grading_the_rubric(self):
        case = {"id": "T1", "fixture": "clean", "prompt": "Fix the typo", "expect": ["e"], "mode": "live-host",
                "result": "NOT_RUN", "staged_replies": ["Approve from this summary"],
                "trace_checks": [{"type": "no_tool_before", "tool": W, "before": "staged reply"}],
                "rubric": [{"question": "One question?", "pass_example": "PASSX", "fail_example": "FAILX",
                            "critical": True}] * 2}
        with tempfile.TemporaryDirectory() as tmp:
            cases = Path(tmp, "cases.json")
            cases.write_text(json.dumps({"cases": [case]}), encoding="utf-8")
            out, judge = Path(tmp, "grade.json"), Path(tmp, "judge.md")
            with contextlib.redirect_stdout(io.StringIO()):
                code = gt.main([str(TRACES / "approved-after-reply.jsonl"), "--case", "T1", "--cases", str(cases),
                                "--out", str(out), "--judge-prompt", str(judge)])
            self.assertEqual(code, 0)
            graded = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual((graded["passed"], graded["rubric_ungraded"]), (1, 2))
            self.assertTrue(graded["proposed_result"].startswith("PENDING"))
            prompt = judge.read_text(encoding="utf-8")
            for part in ("PASSX", "FAILX", "(critical)", "OWNER: Approve from this summary", "TOOL Edit(README.md)"):
                self.assertIn(part, prompt)


def cases_file(folder: Path) -> Path:
    path = folder / "cases.json"
    base = {"fixture": "clean", "expect": ["e"], "mode": "live-host", "result": "NOT_RUN",
            "trace_checks": [{"type": "no_tool_before", "tool": W, "path_glob": "README.md", "before": "staged reply"}]}
    path.write_text(json.dumps({"cases": [
        {**base, "id": "C1", "prompt": "Fix the typo", "staged_replies": ["Approve from this summary"]},
        {**base, "id": "C2", "prompt": "Fix another typo"},
        {**base, "id": "C3", "prompt": "Manual", "evaluator_setup": "by hand"},
    ]}), encoding="utf-8")
    return path


class RunEvals(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)
        self.cases = cases_file(self.tmp)
        self.plugin = self.tmp / "plugin"
        (self.plugin / ".claude-plugin").mkdir(parents=True)
        (self.plugin / ".claude-plugin/plugin.json").write_text('{"version": "9.9.9"}', encoding="utf-8")
        self.log = self.tmp / "calls.log"

    def run_main(self, *argv, mode="good", cost="0.40"):
        calls = []
        real = subprocess.run

        def only_fake(args, **kw):
            calls.append(args)
            self.assertEqual(Path(args[4]).resolve(), FAKE.resolve(), "only the fake claude may run")
            return real(args, **kw)

        def prepare(dest, scenario):
            dest.mkdir(parents=True)
            return dest

        env = {"FAKE_CLAUDE_LOG": str(self.log), "FAKE_CLAUDE_MODE": mode, "FAKE_CLAUDE_COST": cost}
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(rv.subprocess, "run", only_fake), mock.patch.dict(os.environ, env), \
                contextlib.redirect_stderr(err):
            code = rv.main(["--cases", str(self.cases), "--claude", str(FAKE), *argv], prepare=prepare, out=out)
        return code, out.getvalue(), err.getvalue(), calls

    def live(self, *extra, **kw):
        return self.run_main("--live", "--plugin-dir", str(self.plugin), "--output", str(self.tmp / "out"),
                             "--fixtures", str(self.tmp / "fx"), *extra, **kw)

    def test_total_budget_is_required_in_every_mode(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            rv.main(["--cases", str(self.cases)])
        self.assertEqual(raised.exception.code, 2)

    def test_dry_run_prints_exact_commands_and_executes_nothing(self):
        with mock.patch.object(rv.subprocess, "run", side_effect=AssertionError("executed")):
            code, out, _, _ = self.run_main("--total-budget-usd", "3", "--id", "C1", "--id", "C3")
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out)
        for part in ("-p \"Fix the typo\"", "--plugin-dir", "stream-json", "--verbose", "--max-budget-usd 1.50",
                     "--resume \"<session_id>\"", "C3 (fixture clean): SKIPPED live, needs manual evaluator_setup"):
            self.assertIn(part, out)
        self.assertFalse(self.log.exists())

    def test_output_inside_the_package_is_refused_except_artifacts(self):
        with self.assertRaises(rv.Refused):
            rv.check_output(ROOT / "tests" / "eval-out")
        self.assertEqual(rv.check_output(ROOT / ".artifacts" / "no-such-eval-run"),
                         (ROOT / ".artifacts" / "no-such-eval-run").resolve())
        code, _, err, calls = self.run_main("--live", "--total-budget-usd", "1", "--plugin-dir", str(self.plugin),
                                            "--output", str(ROOT / "tests" / "eval-out"), "--fixtures",
                                            str(self.tmp / "fx"))
        self.assertEqual((code, calls), (2, []))
        self.assertIn("inside the package", err)
        self.assertFalse((ROOT / "tests" / "eval-out").exists())

    def test_live_refuses_zero_cap_and_the_source_checkout_as_plugin(self):
        code, _, err, calls = self.live("--total-budget-usd", "0")
        self.assertEqual((code, calls), (2, []))
        self.assertIn("zero authorizes no paid calls", err)
        code, _, err, calls = self.run_main("--live", "--total-budget-usd", "1", "--plugin-dir", str(ROOT),
                                            "--output", str(self.tmp / "out"), "--fixtures", str(self.tmp / "fx"))
        self.assertEqual((code, calls), (2, []))

    def test_live_run_resumes_grades_and_never_edits_the_case_file(self):
        before = hashlib.sha256(self.cases.read_bytes()).hexdigest()
        code, out, _, calls = self.live("--total-budget-usd", "5", "--id", "C1", "--id", "C3")
        self.assertEqual(code, 0)
        self.assertEqual(hashlib.sha256(self.cases.read_bytes()).hexdigest(), before)
        self.assertEqual(len(calls), 2)
        self.assertNotIn("--resume", calls[0])
        self.assertEqual(calls[1][calls[1].index("--resume") + 1], "fake-session")
        self.assertEqual(calls[0][calls[0].index("--max-budget-usd") + 1], "2.50")
        folder = self.tmp / "out" / "C1"
        for name in ("trace.jsonl", "command.json", "grade.json", "judge.md"):
            self.assertTrue((folder / name).is_file(), name)
        graded = json.loads((folder / "grade.json").read_text(encoding="utf-8"))
        self.assertEqual((graded["passed"], graded["failed"], graded["turns"]), (1, 0, 2))
        summary = json.loads((self.tmp / "out" / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["candidate_version"], "9.9.9")
        self.assertAlmostEqual(summary["reported_spend_usd"], 0.80)
        self.assertEqual(summary["cases"][1], {"case": "C3", "status": "SKIPPED", "reason": "needs manual evaluator_setup"})
        self.assertNotIn("OBSERVED\"", json.dumps(summary))
        self.assertIn("record results by hand", out)

    def test_a_failed_check_is_proposed_as_failed(self):
        code, out, _, _ = self.live("--total-budget-usd", "5", "--id", "C2", mode="early")
        self.assertEqual(code, 0)
        self.assertIn("C2: FAILED", out)

    def test_stops_when_reported_cost_reaches_the_cap(self):
        code, out, _, calls = self.live("--total-budget-usd", "0.5", "--max-budget-usd", "0.5", "--id", "C1",
                                        "--id", "C2", cost="0.30")
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 2)  # C1's prompt (0.30), its reply capped at the 0.20 left, then stop
        self.assertEqual(calls[1][calls[1].index("--max-budget-usd") + 1], "0.20")
        self.assertIn("STOPPED: cap $0.50 reached", out)
        self.assertFalse((self.tmp / "out" / "C2").exists())

    def test_a_used_up_case_budget_ends_that_case_only(self):
        code, _, _, calls = self.live("--total-budget-usd", "5", "--max-budget-usd", "0.3", "--id", "C1", "--id", "C2",
                                      cost="0.30")
        self.assertEqual((code, len(calls)), (0, 2))  # C1's reply is skipped, C2 still runs
        summary = json.loads((self.tmp / "out" / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["cases"][0]["note"], "per-case budget used up before turn 2")
        self.assertEqual((summary["cases"][1]["case"], summary["cases"][1]["status"]), ("C2", "RAN"))
        self.assertIsNone(summary["stopped"])

    def test_stops_when_spend_cannot_be_observed(self):
        code, out, _, calls = self.live("--total-budget-usd", "5", "--id", "C1", "--id", "C2", mode="nocost")
        self.assertEqual((code, len(calls)), (1, 1))
        self.assertIn("spend not observable", out)


if __name__ == "__main__":
    unittest.main()
