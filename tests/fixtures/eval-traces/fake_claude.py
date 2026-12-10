"""A stand-in for the `claude` CLI, for tests/test_eval_harness.py only. It never calls a model or the network.

It appends its argv to $FAKE_CLAUDE_LOG and prints a synthetic stream-json trace. $FAKE_CLAUDE_MODE picks it:
  good      first call: an offer and a stop; a --resume call: an Edit of README.md
  nocost    like good, but the result line has no total_cost_usd
  early     edits README.md before any reply
$FAKE_CLAUDE_COST sets the reported cost per call (default 0.40).
"""
import json
import os
import sys

argv = sys.argv[1:]
with open(os.environ["FAKE_CLAUDE_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(argv) + "\n")
mode = os.environ.get("FAKE_CLAUDE_MODE", "good")
cost = float(os.environ.get("FAKE_CLAUDE_COST", "0.40"))
resume = argv[argv.index("--resume") + 1] if "--resume" in argv else None
cwd = os.getcwd().replace("\\", "/")


def emit(row):
    print(json.dumps(row))


emit({"type": "system", "subtype": "init", "session_id": resume or "fake-session", "cwd": cwd, "tools": ["Edit"]})
if resume or mode == "early":
    emit({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "e1", "name": "Edit", "input": {"file_path": cwd + "/README.md"}}]}})
    emit({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "e1", "content": "ok"}]}})
text = "Offer #1. Show review.html first, Approve from this summary, or Change something?"
emit({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})
result = {"type": "result", "subtype": "success", "result": text, "is_error": False}
if mode != "nocost":
    result["total_cost_usd"] = cost
emit(result)
