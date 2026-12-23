#!/usr/bin/env python3
"""The optional time and task tracker (docs/plans/2026-12-21-auto-time-and-task-logging).

Registered for UserPromptSubmit, Stop (the end of a turn), SessionEnd and, as a second group beside the duplicate-skills
check, SessionStart (a short reminder of the current tasks). With no service connected in the machine's
tracking settings it exits at once: no network call, no output. Otherwise it keeps a Clockify timer for the workflow
task the session is on, or for the working folder when the session has no task, and the status of the task's Salt card
(hooks/tracker_lib/engine.py and salt.py). It never blocks a prompt: every failure is one line in the hook log, every
remote call stops after 5 seconds and one run after 12. Its only output is one fixed note, at the first turn end of a
session with no task while Clockify is in ask mode: a Stop `block` that makes the agent ask the owner one question.
The Clockify key is read only from CLOCKIFY_API_KEY, Salt's address and token only from WORKFLOW_AXA_SALT_URL and
WORKFLOW_AXA_SALT_TOKEN; none of them is ever printed, logged or saved.

`tracker.py --check`, `--projects` and `--find-board <words>` are read-only help for the setup skill (tracker_lib/check.py),
and `--report today|yesterday` prints the hours and the In Progress cards for the recap (tracker_lib/recap.py).

Hooks run as `python -I hooks/tracker.py`, and -I leaves the script's folder off sys.path, so this file puts its own
folder first, as the other hooks do.
"""
from __future__ import annotations

import json
import os
import sys

if os.path.dirname(os.path.abspath(__file__)) not in sys.path:  # -I leaves the script's folder off sys.path
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def setup_help(argv: list[str]) -> int:
    """`--check`, `--projects` and `--find-board <words>`: read-only help for the setup, run by the owner (hooks never pass arguments)."""
    try:
        from tracker_lib import check, recap
        return recap.main(argv) if argv[0] == "--report" else check.main(argv)
    except Exception as exc:
        print(f"The check could not run: {type(exc).__name__}")
        return 2


def main() -> int:
    if sys.argv[1:2] in (["--check"], ["--find-board"], ["--projects"], ["--report"]):
        return setup_help(sys.argv[1:])
    try:
        from datetime import datetime, timezone

        from tracker_lib import config as settings
        from tracker_lib import engine
        from tracker_lib.clockify import Budget, Clockify
        from tracker_lib.salt import Salt
        from tracker_lib.state import Store

        config = settings.load()
        if not config.connected():
            return 0
        event = json.loads(sys.stdin.read() or "{}")
        if not isinstance(event, dict):
            return 0
        api = cards = None
        budget = Budget()
        if config.clockify != "off" and config.key:
            api = Clockify(config.key, config.clockify_url, Store(config.folder), budget)
        if config.salt != "off" and config.salt_url and config.salt_token:
            cards = Salt(config.salt_url, config.salt_token, Store(config.folder), budget)
        note = engine.handle(event, config, lambda: datetime.now(timezone.utc), api, cards)
        if note and event.get("hook_event_name") == "Stop":
            sys.stdout.write(json.dumps({"decision": "block", "reason": note}))
        elif note and event.get("hook_event_name") in ("UserPromptSubmit", "SessionStart"):
            sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": event["hook_event_name"],
                                                                 "additionalContext": note}}))
    except Exception as exc:
        try:
            from lib import state as hook_state
            hook_state.log_event("tracker", "", "error", "tracker-crashed", error=exc)
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
