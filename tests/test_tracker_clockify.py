"""T2 of docs/plans/2026-12-21-auto-time-and-task-logging: the tracker's engine with Clockify in auto mode (R3, R4, R13,
R14, A2, A7, A8, A11). The engine runs against a fake Clockify; tests/test_tracker_process.py runs the real hook command
against a fake server."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from test_approval_hook import ROOT, Rows, load_hook

HOOKS = str(ROOT / "hooks")
if HOOKS not in sys.path:
    sys.path.insert(0, HOOKS)

from lib import state as hook_state  # noqa: E402
from tracker_lib import approval_link, tasks  # noqa: E402
from tracker_lib import engine  # noqa: E402
from tracker_lib.clockify import ISO, ClockifyError, parse, stamp  # noqa: E402
from tracker_lib.config import Config  # noqa: E402
from tracker_lib.state import LockBusy, Store  # noqa: E402

KEY = "SECRET-KEY-do-not-leak-123"
TASK = "2026-12-21-vat-rounding"
OTHER = "2026-12-21-invoice-export"
NETWORK = ("running", "start", "add", "stop", "started_at", "rename")


def plan(title: str, phase: str = "implementing") -> str:
    return f"# {title}\n\n## Current checkpoint\n- Updated / phase: 2026-12-21; {phase}\n- Playbook: feature\n"


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 21, 10, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: int) -> None:
        self.now += timedelta(**delta)


class FakeClockify:
    """Clockify as the engine uses it: one running timer per person, entries with ISO times."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.entries: list[dict] = []
        self.projects = {"kemwell": "p-kemwell", "work": "p-work"}
        self.lose_reply_once = False
        self.fail: ClockifyError | None = None
        self.lock = threading.Lock()

    def network(self) -> list[str]:
        return [c[0] for c in self.calls if c[0] in NETWORK]

    def check(self, name: str, *args) -> None:
        with self.lock:
            self.calls.append((name, *args))
        if self.fail is not None and name in NETWORK:
            raise self.fail

    def project_id(self, name: str) -> str | None:
        self.check("project_id", name)
        return self.projects.get(name.lower())

    def running(self) -> dict | None:
        self.check("running")
        return next((e for e in self.entries if "end" not in e["timeInterval"]), None)

    def begin(self, entry: dict) -> dict:
        with self.lock:
            entry["id"] = f"e{len(self.entries) + 1}"
            self.entries.append(entry)
        return entry

    def start(self, project_id: str, description: str, at: datetime) -> dict:
        self.check("start", project_id, description, stamp(at))
        made = self.begin({"projectId": project_id, "description": description,
                           "timeInterval": {"start": stamp(at)}})
        if self.lose_reply_once:
            self.lose_reply_once = False
            raise ClockifyError("POST /time-entries: timed out", 0)
        return made

    def add(self, project_id: str, description: str, start: datetime, end: datetime) -> dict:
        self.check("add", project_id, description, stamp(start), stamp(end))
        return self.begin({"projectId": project_id, "description": description,
                           "timeInterval": {"start": stamp(start), "end": stamp(end)}})

    def stop(self, at: datetime) -> None:
        self.check("stop", stamp(at))
        current = next((e for e in self.entries if "end" not in e["timeInterval"]), None)
        if current:
            current["timeInterval"]["end"] = stamp(at)

    def rename(self, entry_id: str, description: str) -> None:
        self.check("rename", entry_id, description)
        for entry in self.entries:
            if entry["id"] == entry_id:
                entry["description"] = description

    def started_at(self, start: datetime) -> list[dict]:
        self.check("started_at", stamp(start))
        return [e for e in self.entries if e["timeInterval"]["start"] == stamp(start)]

    def by_hand(self, start: datetime, project_id: str = "p-work") -> None:
        self.begin({"projectId": project_id, "description": "typed by me", "timeInterval": {"start": stamp(start)}})


class EngineCase(unittest.TestCase):

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.repo = self.base / "kemwell-shop"
        (self.repo / ".git").mkdir(parents=True)
        for slug, title in ((TASK, "Round VAT per line"), (OTHER, "Export invoices")):
            (self.repo / "docs/plans" / slug).mkdir(parents=True)
            (self.repo / "docs/plans" / slug / "PLAN.md").write_text(plan(title), encoding="utf-8")
        self.log = self.base / "hook.log"
        patched = mock.patch.dict(os.environ, {"WORKFLOW_AXA_HOOK_LOG": str(self.log),
                                               "WORKFLOW_AXA_HOME": str(self.base / "home")})
        patched.start()
        self.addCleanup(patched.stop)
        saved = hook_state.CACHE_DIR
        hook_state.CACHE_DIR = self.base / "gate-cache"
        self.addCleanup(setattr, hook_state, "CACHE_DIR", saved)
        self.folder = self.base / "home" / "tracker"
        self.clock = Clock()
        self.api = FakeClockify()
        self.config = self.make_config()
        self.rows: dict[str, Rows] = {}

    def make_config(self, clockify: str = "auto", salt: str = "off", **extra) -> Config:
        return Config(clockify, salt, "follow", {"kemwell": "Kemwell"}, "Work", None, KEY, self.folder,
                      "http://127.0.0.1:9")

    def transcript(self, session: str, task: str | None) -> Path:
        rows = self.rows.setdefault(session, Rows().router())
        if task:
            rows.owner(f"pick up docs/plans/{task}")
        path = self.base / f"{session}.jsonl"
        rows.write(path)
        return path

    def event(self, name: str, session: str = "s1", task: str | None = TASK, cwd: Path | None = None,
              **extra) -> dict:
        path = self.transcript(session, task)
        return {"hook_event_name": name, "session_id": session, "cwd": str(cwd or self.repo),
                "transcript_path": str(path), **extra}

    def fire(self, name: str, session: str = "s1", task: str | None = TASK, api=None, **extra) -> None:
        engine.handle(self.event(name, session, task, **extra), self.config, self.clock,
                      self.api if api is None else api)

    def state(self) -> dict:
        return json.loads((self.folder / "state.json").read_text(encoding="utf-8"))

    def logged(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines() if line.strip()]

    def codes(self) -> list[str]:
        return [e["code"] for e in self.logged() if e.get("hook") == "tracker"]

    def set_phase(self, phase: str, task: str = TASK) -> None:
        (self.repo / "docs/plans" / task / "PLAN.md").write_text(plan("Round VAT per line", phase), encoding="utf-8")


class AutoTimer(EngineCase):

    def test_the_first_prompt_of_a_known_task_starts_one_timer_on_the_mapped_project(self):
        self.fire("UserPromptSubmit", prompt="please fix the secret rounding bug")
        self.assertEqual(self.api.network(), ["running", "start"])
        entry = self.api.entries[0]
        self.assertEqual((entry["projectId"], entry["description"], entry["timeInterval"]["start"]),
                         ("p-kemwell", "Round VAT per line", "2026-12-21T10:00:00Z"))

    def test_another_folder_uses_the_default_project(self):
        other = self.base / "plain-shop"
        (other / ".git").mkdir(parents=True)
        (other / "docs/plans").mkdir(parents=True)
        os.replace(self.repo / "docs/plans" / TASK, other / "docs/plans" / TASK)
        self.fire("UserPromptSubmit", cwd=other)
        self.assertEqual(self.api.entries[0]["projectId"], "p-work")

    def test_a_second_prompt_on_the_same_task_writes_nothing(self):
        self.fire("UserPromptSubmit")
        self.api.calls.clear()
        self.clock.advance(minutes=3)
        self.fire("UserPromptSubmit")
        self.assertEqual(self.api.network(), ["running"])
        self.assertEqual(len(self.api.entries), 1)

    def test_a_normal_prompt_makes_at_most_one_clockify_call(self):
        self.fire("UserPromptSubmit")
        for _ in range(3):
            self.api.calls.clear()
            self.clock.advance(minutes=2)
            self.fire("UserPromptSubmit")
            self.assertLessEqual(len(self.api.network()), 1)

    def test_a_turn_end_with_the_timer_running_makes_no_call(self):
        self.fire("UserPromptSubmit")
        self.api.calls.clear()
        self.clock.advance(minutes=4)
        self.fire("Stop")
        self.assertEqual(self.api.network(), [])
        self.assertEqual(self.state()["entry"]["last"], "2026-12-21T10:04:00Z")

    def test_the_description_is_the_task_name_and_no_prompt_text_is_kept(self):
        self.fire("UserPromptSubmit", prompt="the customer's secret rounding bug")
        self.assertEqual(self.api.entries[0]["description"], "Round VAT per line")
        everything = " ".join(p.read_text(encoding="utf-8", errors="replace") for p in self.folder.rglob("*")
                              if p.is_file())
        self.assertNotIn("secret rounding", everything)
        self.assertNotIn(KEY, everything)

    def test_working_on_another_task_stops_the_first_entry_and_starts_the_next_without_overlap(self):
        self.fire("UserPromptSubmit", "s1", TASK)
        self.clock.advance(minutes=10)
        self.fire("UserPromptSubmit", "s2", OTHER)
        first, second = self.api.entries
        self.assertEqual(first["timeInterval"]["end"], "2026-12-21T10:10:00Z")
        self.assertEqual((second["timeInterval"]["start"], second["description"]),
                         ("2026-12-21T10:10:00Z", "Export invoices"))
        self.assertEqual(len([e for e in self.api.entries if "end" not in e["timeInterval"]]), 1)

    def test_a_turn_end_in_a_background_session_does_not_take_the_timer(self):
        self.fire("UserPromptSubmit", "s1", TASK)
        self.clock.advance(minutes=10)
        self.fire("UserPromptSubmit", "s2", OTHER)
        self.api.calls.clear()
        self.clock.advance(minutes=2)
        self.fire("Stop", "s1", TASK)
        self.assertEqual(self.api.network(), [])
        self.assertEqual(self.api.entries[1]["description"], "Export invoices")

    def test_delivered_paused_stopped_blocked_and_cancelled_end_the_entry(self):
        for phase in ("closed", "paused", "stopped", "blocked", "cancelled", "Closed"):
            with self.subTest(phase=phase):
                self.setUp()
                self.fire("UserPromptSubmit")
                self.clock.advance(minutes=7)
                self.set_phase(phase)
                self.fire("Stop")
                self.assertEqual(self.api.entries[0]["timeInterval"]["end"], "2026-12-21T10:07:00Z")
                self.api.calls.clear()
                self.clock.advance(minutes=2)
                self.fire("UserPromptSubmit")
                self.assertEqual(self.api.network(), [])
                self.assertEqual(len(self.api.entries), 1)

    def test_other_phases_and_unreadable_lines_keep_the_task_active(self):
        for phase in ("implementing", "verifying", "awaiting approval", "investigating", "", "specifying; closed later"):
            with self.subTest(phase=phase):
                self.assertEqual(tasks.phase_of(self.write_phase(phase)), tasks.ACTIVE)
        folder = self.repo / "docs/plans" / TASK
        (folder / "PLAN.md").write_text("# T\n\n## Current checkpoint\n- Updated / phase: closed\n", encoding="utf-8")
        self.assertEqual(tasks.phase_of(folder), tasks.ACTIVE)  # no date and semicolon: unreadable, so active
        (folder / "PLAN.md").write_text("no checkpoint at all", encoding="utf-8")
        self.assertEqual(tasks.phase_of(folder), tasks.ACTIVE)
        self.assertEqual(tasks.phase_of(self.base / "missing"), tasks.ACTIVE)

    def write_phase(self, phase: str) -> Path:
        self.set_phase(phase)
        return self.repo / "docs/plans" / TASK

    def test_an_idle_gap_closes_the_entry_at_the_last_activity_plus_grace_and_starts_a_new_one(self):
        self.fire("UserPromptSubmit")
        self.clock.advance(minutes=2)
        self.fire("Stop")
        self.clock.advance(minutes=30)
        self.fire("UserPromptSubmit")
        first, second = self.api.entries
        self.assertEqual(first["timeInterval"]["end"], "2026-12-21T10:07:00Z")
        self.assertEqual(second["timeInterval"]["start"], "2026-12-21T10:32:00Z")

    def test_the_session_end_stops_the_entry_it_started(self):
        self.fire("UserPromptSubmit")
        self.clock.advance(minutes=9)
        self.fire("SessionEnd")
        self.assertEqual(self.api.entries[0]["timeInterval"]["end"], "2026-12-21T10:09:00Z")
        self.assertIsNone(self.state()["entry"])

    def test_the_session_end_of_another_session_leaves_the_timer_alone(self):
        self.fire("UserPromptSubmit", "s1", TASK)
        self.fire("SessionEnd", "s2", None)
        self.assertNotIn("end", self.api.entries[0]["timeInterval"])


class TimeBeforeTheTaskIsKnown(EngineCase):

    def test_earlier_prompts_are_written_when_the_task_becomes_known_starting_at_the_first_prompt(self):
        self.fire("UserPromptSubmit", task=None)
        self.assertEqual(self.api.network(), [])
        self.clock.advance(minutes=3)
        self.fire("Stop", task=TASK)
        self.assertEqual(self.api.entries[0]["timeInterval"]["start"], "2026-12-21T10:00:00Z")
        self.assertNotIn("end", self.api.entries[0]["timeInterval"])
        self.assertEqual(self.api.entries[0]["description"], "Round VAT per line")

    def test_idle_hours_before_the_task_was_known_are_never_billed(self):
        self.fire("UserPromptSubmit", task=None)
        self.clock.advance(minutes=2)
        self.fire("Stop", task=None)
        self.clock.advance(hours=3)
        self.fire("UserPromptSubmit", task=None)
        self.clock.advance(minutes=5)
        self.fire("Stop", task=TASK)
        closed, running = self.api.entries
        self.assertEqual((closed["timeInterval"]["start"], closed["timeInterval"]["end"]),
                         ("2026-12-21T10:00:00Z", "2026-12-21T10:07:00Z"))
        self.assertEqual(running["timeInterval"]["start"], "2026-12-21T13:02:00Z")
        self.assertNotIn("end", running["timeInterval"])

    def test_a_session_with_no_task_writes_nothing_before_its_first_turn_end(self):
        """T4 logs such a session by its folder at its first turn end (tests/test_tracker_modes.py)."""
        self.fire("UserPromptSubmit", task=None)
        self.fire("UserPromptSubmit", task=None)
        self.assertEqual(self.api.calls, [])


class AskModeAndNothingConnected(EngineCase):

    def test_ask_mode_records_the_times_and_writes_nothing(self):
        self.config = self.make_config(clockify="ask")
        self.fire("UserPromptSubmit")
        self.clock.advance(minutes=2)
        self.fire("Stop")
        self.assertEqual(self.api.calls, [])
        self.assertEqual(self.state()["tasks"][TASK]["activity"], ["2026-12-21T10:00:00Z", "2026-12-21T10:02:00Z"])

    def test_nothing_connected_does_nothing_at_all(self):
        self.config = self.make_config(clockify="off", salt="off")
        self.fire("UserPromptSubmit")
        self.assertEqual(self.api.calls, [])
        self.assertFalse(self.folder.exists())
        self.assertEqual(self.logged(), [])

    def test_other_events_are_ignored(self):
        engine.handle({"hook_event_name": "PreToolUse", "session_id": "s1"}, self.config, self.clock, self.api)
        engine.handle({"hook_event_name": "UserPromptSubmit"}, self.config, self.clock, self.api)
        self.assertEqual(self.api.calls, [])


class TimersThatAreNotOurs(EngineCase):

    def test_a_timer_started_by_hand_is_never_stopped_edited_or_adopted(self):
        self.api.by_hand(self.clock.now - timedelta(minutes=5))
        self.fire("UserPromptSubmit")
        self.clock.advance(minutes=3)
        self.fire("UserPromptSubmit")
        self.assertEqual(self.api.network(), ["running", "running"])
        self.assertEqual(len(self.api.entries), 1)
        self.assertNotIn("end", self.api.entries[0]["timeInterval"])
        self.assertIn("foreign-timer", self.codes())

    def test_a_timer_stopped_by_hand_is_not_restarted_while_the_work_goes_on(self):
        self.fire("UserPromptSubmit")
        self.api.entries[0]["timeInterval"]["end"] = "2026-12-21T10:02:00Z"
        self.clock.advance(minutes=5)
        self.fire("UserPromptSubmit")
        self.clock.advance(minutes=5)
        self.fire("UserPromptSubmit")
        self.assertEqual(len(self.api.entries), 1)
        self.assertIn("timer-gone", self.codes())

    def test_after_an_idle_gap_the_stopped_by_hand_task_is_tracked_again(self):
        self.fire("UserPromptSubmit")
        self.api.entries[0]["timeInterval"]["end"] = "2026-12-21T10:02:00Z"
        self.clock.advance(minutes=5)
        self.fire("UserPromptSubmit")
        self.clock.advance(minutes=45)
        self.fire("UserPromptSubmit")
        self.assertEqual(len(self.api.entries), 2)
        self.assertEqual(self.api.entries[1]["timeInterval"]["start"], "2026-12-21T10:50:00Z")


class FailuresNeverBlock(EngineCase):

    def test_an_unreachable_clockify_is_one_log_line_and_the_prompt_goes_on(self):
        self.api.fail = ClockifyError("GET /user/x/time-entries: URLError", 0)
        self.fire("UserPromptSubmit")
        self.assertEqual(self.codes(), ["clockify-failed"])
        self.assertEqual(self.state()["tasks"][TASK]["activity"], ["2026-12-21T10:00:00Z"])
        self.assertNotIn(KEY, self.log.read_text(encoding="utf-8"))

    def test_a_wrong_key_is_one_log_line_without_the_key(self):
        self.api.fail = ClockifyError("GET /user: HTTP 401", 401)
        self.fire("UserPromptSubmit")
        lines = self.logged()
        self.assertEqual([e["code"] for e in lines], ["clockify-failed"])
        self.assertNotIn(KEY, json.dumps(lines))

    def test_after_too_many_requests_the_tracker_waits_before_the_next_call(self):
        self.api.fail = ClockifyError("GET /x: HTTP 429", 429)
        self.fire("UserPromptSubmit")
        self.api.fail = None
        self.api.calls.clear()
        self.clock.advance(minutes=1)
        self.fire("UserPromptSubmit")
        self.assertEqual(self.api.network(), [])
        self.clock.advance(minutes=2)
        self.fire("UserPromptSubmit")
        self.assertEqual(self.api.network(), ["running", "start"])

    def test_a_lost_reply_never_makes_a_second_entry(self):
        self.api.lose_reply_once = True
        self.fire("UserPromptSubmit")
        self.assertEqual(len(self.api.entries), 1)
        self.assertEqual(self.codes(), ["clockify-failed"])
        self.clock.advance(minutes=2)
        self.fire("UserPromptSubmit")
        self.assertEqual(len(self.api.entries), 1)
        self.assertEqual(self.state()["entry"]["id"], "e1")
        self.clock.advance(minutes=2)
        self.fire("SessionEnd")
        self.assertEqual(self.api.entries[0]["timeInterval"]["end"], "2026-12-21T10:04:00Z")

    def test_a_lost_reply_of_a_closed_entry_is_found_before_it_is_written_again(self):
        self.fire("UserPromptSubmit", task=None)
        self.clock.advance(hours=1)
        self.fire("UserPromptSubmit", task=None)
        self.clock.advance(minutes=1)
        real_add, calls = self.api.add, []

        def lose(*args):
            made = real_add(*args)
            calls.append(made)
            if len(calls) == 1:
                raise ClockifyError("POST: timed out", 0)
            return made

        with mock.patch.object(self.api, "add", side_effect=lose):
            self.fire("Stop", task=TASK)
            self.clock.advance(minutes=1)
            self.fire("UserPromptSubmit", task=TASK)
        starts = [e["timeInterval"]["start"] for e in self.api.entries]
        self.assertEqual(len(starts), len(set(starts)), starts)

    def test_a_damaged_state_file_starts_fresh(self):
        self.folder.mkdir(parents=True)
        (self.folder / "state.json").write_text("{not json", encoding="utf-8")
        self.fire("UserPromptSubmit")
        self.assertEqual(len(self.api.entries), 1)
        for text in ('[]', '{"v": 2}', '{"v": 1, "tasks": 5}'):
            (self.folder / "state.json").write_text(text, encoding="utf-8")
            self.assertEqual(Store(self.folder).load()["tasks"], {})

    def test_a_busy_lock_skips_the_event_with_one_log_line(self):
        with mock.patch.object(Store, "locked", side_effect=LockBusy("state.lock")):
            self.fire("UserPromptSubmit")
        self.assertEqual(self.codes(), ["lock-busy"])
        self.assertEqual(self.api.calls, [])

    def test_the_run_ends_when_the_time_budget_is_spent(self):
        from tracker_lib.clockify import Budget, OutOfTime
        clock = iter([0.0, 0.0, 11.9])
        budget = Budget(clock=lambda: next(clock))
        self.assertEqual(budget.timeout(), 5.0)
        with self.assertRaises(OutOfTime):
            budget.timeout()


class LockAndTwoSessions(EngineCase):

    def test_two_sessions_at_once_share_the_state_and_make_one_entry(self):
        events = [self.event("UserPromptSubmit", "s1", TASK), self.event("UserPromptSubmit", "s2", TASK)]
        threads = [threading.Thread(target=engine.handle, args=(e, self.config, self.clock, self.api))
                   for e in events]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
        self.assertEqual(len(self.api.entries), 1)
        self.assertEqual(self.state()["v"], 1)

    def test_a_held_lock_refuses_a_second_holder_and_a_stale_one_is_taken_over(self):
        store = Store(self.base / "locks")
        with store.locked():
            with self.assertRaises(LockBusy):
                with store.locked(wait=0.2):
                    pass
        old = datetime.now().timestamp() - 120
        (self.base / "locks" / "state.lock").write_text("", encoding="utf-8")
        os.utime(self.base / "locks" / "state.lock", (old, old))
        with store.locked(wait=0.2):
            pass
        self.assertFalse((self.base / "locks" / "state.lock").exists())


class SameTaskAsTheApprovalHook(EngineCase):

    def test_the_tracker_and_the_approval_hook_find_the_same_task_in_the_same_transcript(self):
        approval = load_hook()
        for task in (TASK, OTHER, None):
            with self.subTest(task=task):
                path = self.transcript(f"cmp-{task}", task)
                events = approval.read_events(path, self.repo)
                wanted = approval.session_task(events)
                found, root = approval_link.current_task(str(path), str(self.repo))
                self.assertEqual(found, wanted)
                self.assertEqual(root, self.repo if task else None)

    def test_an_unreadable_transcript_or_a_missing_task_folder_means_no_task(self):
        self.assertEqual(approval_link.current_task(str(self.base / "nope.jsonl"), str(self.repo)), (None, None))
        self.assertEqual(approval_link.current_task("", str(self.repo)), (None, None))
        path = self.transcript("ghost", "2026-12-21-no-such-task")
        self.assertEqual(approval_link.current_task(str(path), str(self.repo)), (None, None))


class NamesAndProjects(unittest.TestCase):

    def test_the_task_name_is_the_first_heading_else_the_folder_without_its_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "2026-12-21-vat-rounding"
            folder.mkdir()
            self.assertEqual(tasks.name_of(folder), "vat rounding")
            (folder / "PLAN.md").write_text("# Round VAT per line\n\ntext", encoding="utf-8")
            self.assertEqual(tasks.name_of(folder), "Round VAT per line")
            (folder / "PLAN.md").write_text("# " + "x" * 300, encoding="utf-8")
            self.assertEqual(len(tasks.name_of(folder)), 100)

    def test_the_deepest_folder_keyword_wins_and_the_default_is_the_fallback(self):
        mapping = {"kemwell": "Kemwell", "shop": "Shopping"}
        self.assertEqual(tasks.project_name("/work/Kemwell/shop-api", mapping, "Work"), "Shopping")
        self.assertEqual(tasks.project_name("/work/KEMWELL/api", mapping, "Work"), "Kemwell")
        self.assertEqual(tasks.project_name("/work/other", mapping, "Work"), "Work")
        self.assertIsNone(tasks.project_name("/work/other", mapping, None))


class ClockifyClientIsCareful(unittest.TestCase):

    def test_the_stamp_format_round_trips_and_the_config_never_prints_the_key(self):
        moment = datetime(2026, 12, 21, 10, 0, 5, tzinfo=timezone.utc)
        self.assertEqual(parse(stamp(moment)), moment)
        self.assertEqual(stamp(moment), moment.strftime(ISO))
        config = Config("auto", "off", "follow", {}, None, None, KEY, Path("x"), "http://127.0.0.1:9")
        self.assertNotIn(KEY, repr(config))

    def test_only_https_or_a_local_address_replaces_the_clockify_address(self):
        from tracker_lib.config import DEFAULT_CLOCKIFY_URL, clockify_url
        for given, expected in (("", DEFAULT_CLOCKIFY_URL), ("http://evil.example/api", DEFAULT_CLOCKIFY_URL),
                                ("http://localhost.evil.example", DEFAULT_CLOCKIFY_URL),
                                ("http://127.0.0.1:8080/api/", "http://127.0.0.1:8080/api"),
                                ("https://clockify.example/api/v1", "https://clockify.example/api/v1")):
            with self.subTest(given=given):
                self.assertEqual(clockify_url({"WORKFLOW_AXA_CLOCKIFY_URL": given}), expected)


class IdleTimeIsNeverBilled(EngineCase):
    """Review S1 repairs: every way a timer closes stops billing five minutes after the last activity, and a timer
    never overlaps a written entry."""

    def one_turn(self) -> None:
        self.fire("UserPromptSubmit")
        self.clock.advance(minutes=5)
        self.fire("Stop")

    def test_a_session_left_open_and_ended_hours_later_bills_only_the_grace(self):
        self.one_turn()
        self.clock.advance(hours=5)
        self.fire("SessionEnd")
        self.assertEqual(self.api.entries[0]["timeInterval"]["end"], "2026-12-21T10:10:00Z")

    def test_another_task_in_another_session_hours_later_closes_the_first_at_last_activity_plus_grace(self):
        self.one_turn()
        self.clock.advance(hours=4)
        self.fire("UserPromptSubmit", "s2", OTHER)
        first, second = self.api.entries
        self.assertEqual(first["timeInterval"]["end"], "2026-12-21T10:10:00Z")
        self.assertEqual(second["timeInterval"]["start"], "2026-12-21T14:05:00Z")

    def test_a_turn_end_hours_after_the_last_prompt_does_not_stretch_the_entry(self):
        self.one_turn()
        self.clock.advance(hours=3)
        self.fire("Stop")
        self.assertEqual(self.api.entries[0]["timeInterval"]["end"], "2026-12-21T10:10:00Z")
        self.assertIsNone(self.state()["entry"])

    def test_a_session_end_within_the_grace_still_ends_at_that_moment(self):
        self.one_turn()
        self.clock.advance(minutes=2)
        self.fire("SessionEnd")
        self.assertEqual(self.api.entries[0]["timeInterval"]["end"], "2026-12-21T10:07:00Z")

    def test_a_timer_started_after_written_time_does_not_run_over_it(self):
        self.clock.now = datetime(2026, 12, 21, 9, 55, 0, tzinfo=timezone.utc)
        self.fire("UserPromptSubmit", "s2", None)
        self.clock.advance(minutes=5)
        self.fire("UserPromptSubmit", "s1", TASK)
        self.clock.advance(minutes=10)
        self.fire("UserPromptSubmit", "s2", OTHER)
        spans = sorted((e["timeInterval"]["start"], e["timeInterval"].get("end", stamp(self.clock.now)))
                       for e in self.api.entries)
        for (_, end), (start, _) in zip(spans, spans[1:]):
            self.assertLessEqual(end, start, spans)

    def test_a_failed_clockify_call_waits_two_minutes_for_any_error_not_only_429(self):
        self.api.fail = ClockifyError("GET /time-entries: HTTP 500", 500)
        self.fire("UserPromptSubmit")
        self.api.calls.clear()
        self.clock.advance(seconds=20)
        self.fire("UserPromptSubmit")
        self.assertEqual(self.api.network(), [])
        self.api.fail = None
        self.clock.advance(minutes=2)
        self.fire("UserPromptSubmit")
        self.assertEqual(len(self.api.entries), 1)


if __name__ == "__main__":
    unittest.main()
