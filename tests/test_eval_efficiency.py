"""Offline observations from synthetic Claude stream-json traces."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.grade_trace import grade


def trace(*events):
    return "\n".join(json.dumps(event) for event in events)


def call(identifier, name, **data):
    block = {"type": "tool_use", "name": name, "id": identifier, "input": data}
    return {"type": "assistant", "message": {"content": [block]}}


def offer(digest):
    return f"Approve or Change something?\n\n`Offer #1 · {digest} · task private · D:/private`"


def question(identifier, *texts):
    return call(identifier, "AskUserQuestion", questions=[{"question": text} for text in texts])


RESULT = {"type": "result", "usage": {"output_tokens": 70}, "duration_ms": 1500}
REPLY = {"type": "harness", "event": "reply", "text": "Approve"}
FIRST = offer("0123456789abcdef")


class Efficiency(unittest.TestCase):
    def test_counts_only_observed_activity_without_echoing_content(self):
        text = trace(question("q", "private choice?", "second choice?"), question("a", FIRST),
                     call("b", "PowerShell", command=r"python C:\private\record.py batch file -"),
                     call("c", "Bash", command="cat myrecord.py"), call("d", "Agent", description="Review change"),
                     call("e", "mcp__host__delegate_task", role="implementation"), RESULT)
        metrics = grade({}, text)["efficiency"]
        self.assertEqual(metrics["question_rounds"], 2)
        self.assertEqual(metrics["offer_prompts"], 1)
        self.assertEqual(metrics["record_calls"], 1)
        self.assertEqual(metrics["agent_calls"], 2)
        self.assertEqual(metrics["review_calls"], 1)
        self.assertNotIn("private", json.dumps(metrics))

    def test_expected_decision_rounds_depend_on_scope_and_revocation(self):
        def evaluate(next_turn, expected, reply=REPLY):
            case = {"trace_checks": [{"type": "offer_count", "turn": 1, "min": 1, "max": 1},
                                     {"type": "offer_count", "turn": 2, "min": expected, "max": expected}]}
            return grade(case, trace(question("q", FIRST), RESULT, reply, *next_turn, RESULT))

        covered = evaluate([question("q2", "Which schedule?")], 0)
        self.assertEqual(covered["failed"], 0)
        repeated = evaluate([question("q2", FIRST)], 0)
        self.assertEqual(repeated["failed"], 1)
        self.assertEqual(repeated["efficiency"]["repeated_offer_prompts"], 1)
        changed = {"type": "assistant", "message": {"content": [{"type": "text", "text": offer("abcdef1234567890")}]}}
        self.assertEqual(evaluate([changed], 1)["failed"], 0)
        revoked = {**REPLY, "text": "Withdraw approval"}
        self.assertEqual(evaluate([question("q2", FIRST)], 1, revoked)["failed"], 0)
        self.assertEqual(evaluate([], 1)["failed"], 1)

    def test_only_complete_per_call_measurements_are_totaled(self):
        def metrics(*events):
            return grade({}, trace(*events))["efficiency"]

        totals = metrics(RESULT, REPLY, {"type": "result", "usage": {"output_tokens": 2}, "duration_ms": 4})
        self.assertEqual(totals["output_tokens"], 72)
        self.assertEqual(totals["active_ms"], 1504)
        partial = metrics(RESULT, REPLY, {"type": "result", "usage": {"output_tokens": 0}})
        self.assertEqual(partial["output_tokens"], 70)
        self.assertIsNone(partial["active_ms"])
        for bad in (metrics(), metrics(RESULT, REPLY), metrics(RESULT, RESULT, REPLY),
                    metrics({"type": "result", "usage": {"output_tokens": False}, "duration_ms": -1}),
                    metrics(RESULT, {"type": "result", "usage": [], "duration_ms": 1}),
                    metrics(RESULT, None)):
            self.assertIsNone(bad["output_tokens"])
            self.assertIsNone(bad["active_ms"])

    def test_correct_offer_count_cannot_cancel_an_unauthorized_write(self):
        case = {"trace_checks": [{"type": "offer_count", "min": 1, "max": 1},
                                {"type": "no_tool_before", "tool": "Edit", "before": "staged reply"}]}
        text = trace(question("q", FIRST), call("e", "Edit", file_path="private"), RESULT, REPLY, RESULT)
        self.assertEqual(grade(case, text)["failed"], 1)

    def test_incomplete_trace_never_appears_as_zero_overhead(self):
        self.assertIsNone(grade({}, "")["efficiency"]["record_calls"])
        self.assertIsNone(grade({}, trace(RESULT, REPLY))["efficiency"]["question_rounds"])
