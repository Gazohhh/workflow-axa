"""What the tracker does on each hook event (UserPromptSubmit, Stop at turn end, SessionEnd).

The tracker records the times of the owner's prompts and of each turn end, per task. In auto mode a Clockify timer
follows the latest prompt: one timer for the person, on the project the working folder maps to, described with the
task's name only. It stops only an entry it started, never touches a timer started by hand, and never restarts one the
person stopped by hand. Time worked before the task was known is written afterwards from the recorded times, split at
idle gaps, so idle hours are never billed. After each remote write the state is saved at once.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Protocol

from . import approval_link, tasks
from .clockify import ClockifyError, parse, stamp
from .config import Config
from .salt import DONE, IN_PROGRESS, SaltError, shown
from .state import KEEP_SESSIONS_SECONDS, MAX_ACTIVITY, MAX_PENDING, MAX_WRITTEN, LockBusy, Store

IDLE = timedelta(minutes=20)
GRACE = timedelta(minutes=5)
WORKING_LIMIT = timedelta(hours=2)
BACKOFF = timedelta(minutes=2)
FORGET_TASKS = timedelta(days=60)
EVENTS = ("UserPromptSubmit", "Stop", "SessionEnd", "SessionStart")
REMINDER_AGE = timedelta(hours=24)
REMINDER_TASKS = 5
OPERATION = "track clockify"
SALT_OPERATION = "track salt"
FOLDER = "folder:"
DESCRIPTION_LIMIT = 300
FOLDER_QUESTION = "Log this session to Clockify by folder?"
FOLDER_NOTE = (f'This session has no workflow task, and Clockify is in ask mode. Ask the owner exactly this, with the '
               f'question tool and the options Yes and No: "{FOLDER_QUESTION}". Then go on; do nothing else about '
               f'time tracking.')
Interval = tuple[datetime, datetime]


class Api(Protocol):
    def project_id(self, name: str) -> str | None: ...
    def running(self) -> dict[str, Any] | None: ...
    def start(self, project_id: str, description: str, at: datetime) -> dict[str, Any]: ...
    def add(self, project_id: str, description: str, start: datetime, end: datetime) -> dict[str, Any]: ...
    def stop(self, at: datetime) -> None: ...
    def started_at(self, start: datetime) -> list[dict[str, Any]]: ...
    def rename(self, entry_id: str, description: str) -> None: ...


class Cards(Protocol):
    def find_card(self, board: str, title: str) -> tuple[str | None, list[str]]: ...
    def create_card(self, board: str, title: str, status: str, key: str) -> str: ...
    def add_body(self, card: str, text: str, key: str) -> None: ...
    def set_status(self, board: str, card: str, status: str) -> None: ...


def minutes(span: timedelta) -> str:
    total = max(int(span.total_seconds() // 60), 0)
    return f"{total // 60} h {total % 60:02d} min" if total >= 60 else f"{total} min"


def describe(names: list[str]) -> str:
    """The description of the one timer in single mode: every active task's name, at most 300 characters."""
    return ("workflow: " + ", ".join(names))[:DESCRIPTION_LIMIT]


def log(code: str, detail: str = "") -> None:
    from lib import state as hook_state
    hook_state.log_event("tracker", "", "skip", code, detail=detail)


def handle(event: dict[str, Any], config: Config, clock: Callable[[], datetime], api: Api | None,
           salt: Cards | None = None) -> str | None:
    """Do what this event calls for. Never raises: a failure is one line in the hook log and the event goes on.
    Returns the one fixed note for the agent (a folder session in ask mode, at its first turn end), else None."""
    name = str(event.get("hook_event_name") or "")
    if name not in EVENTS or not event.get("session_id") or not config.connected():
        return None
    store = Store(config.folder)
    note: str | None = None
    try:
        with store.locked():
            run = Run(event, config, clock().replace(microsecond=0), api, store, salt)
            try:
                note = run.go()
            except ClockifyError as exc:
                run.state["backoff_until"] = stamp(run.now + BACKOFF)
                log("clockify-failed", str(exc))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                log("tracker-failed", f"{type(exc).__name__}: {exc}")
            finally:
                store.save(run.state)
    except LockBusy:
        log("lock-busy", "another hook run holds the state; this event is skipped")
    except OSError as exc:
        log("state-unwritable", f"{type(exc).__name__}: {exc}")
    return note


def pieces(times: list[datetime]) -> list[Interval]:
    """Recorded times split into pieces of work: a gap longer than the idle limit starts a new piece."""
    found: list[Interval] = []
    for moment in sorted(set(times)):
        if found and moment - found[-1][1] <= IDLE:
            found[-1] = (found[-1][0], moment)
        else:
            found.append((moment, moment))
    return found


def subtract(span: Interval, taken: list[Interval]) -> list[Interval]:
    """The parts of `span` that no interval in `taken` covers, each at least one second long."""
    free = [span]
    for start, end in sorted(taken):
        step: list[Interval] = []
        for low, high in free:
            if end <= low or start >= high:
                step.append((low, high))
                continue
            if start > low:
                step.append((low, start))
            if end < high:
                step.append((end, high))
        free = step
    return [(low, high) for low, high in free if high - low >= timedelta(seconds=1)]


class Run:
    def __init__(self, event: dict[str, Any], config: Config, now: datetime, api: Api | None, store: Store,
                 salt: Cards | None = None) -> None:
        self.event, self.config, self.now, self.api, self.store = event, config, now, api, store
        self.salt = salt
        self.name = str(event["hook_event_name"])
        self.sid = str(event["session_id"])
        self.state = store.load()
        self.state.setdefault("pending_add", None)
        self.was_working = False

    def stamp(self, moment: datetime | None = None) -> str:
        return stamp(moment or self.now)

    def save(self) -> None:
        self.store.save(self.state)

    @property
    def single(self) -> bool:
        return self.config.parallel == "single"

    @property
    def transcript(self) -> str:
        return str(self.event.get("transcript_path") or "")

    def go(self) -> str | None:
        """Handle the event; a turn end closes the session's open turn only after everything it triggers has run."""
        try:
            return self.handle_event()
        finally:
            sess = self.state["sessions"].get(self.sid)
            if self.name == "Stop" and isinstance(sess, dict):
                sess.pop("working", None)

    def handle_event(self) -> str | None:
        if self.name == "SessionStart":
            return self.reminder()
        self.prune()
        sess = self.state["sessions"].setdefault(self.sid, {"pending": [], "task": None, "cwd": "", "last": ""})
        sess["last"], sess["cwd"] = self.stamp(), str(self.event.get("cwd") or sess.get("cwd") or "")
        self.was_working = bool(sess.get("working"))
        if self.name == "UserPromptSubmit":
            sess["working"] = True
        if self.name == "SessionEnd":
            self.end_session()
            return None
        sess["pending"] = sorted(set(sess["pending"]) | {self.stamp()})[-MAX_PENDING:]
        task, root = approval_link.current_task(self.transcript, sess["cwd"])
        task = task or sess.get("task") or self.folder_task(sess)
        if not task:
            return None
        record, adopted = self.adopt(sess, task, root)
        phase = tasks.ACTIVE if task.startswith(FOLDER) else tasks.phase_of(Path(record["folder"]))
        if phase != tasks.ACTIVE:
            self.end_task(task, record, phase)
            return None
        record["phase"] = tasks.ACTIVE
        try:
            note = self.time_step(task, record, sess, adopted)
        finally:
            self.card_step(task, record, tasks.ACTIVE)
        return note or self.near_note(record)

    def reminder(self) -> str | None:
        """The block printed when a session starts: the active tasks touched in the last 24 hours with the time worked
        on each (its pieces, the idle gaps left out), and the timer Clockify is running. It only reads. What Clockify
        returns is cleaned, cut and marked as data."""
        found = []
        for record in self.state["tasks"].values():
            if not isinstance(record, dict) or record.get("phase") != tasks.ACTIVE or not record.get("activity"):
                continue
            times = [parse(a) for a in record["activity"]]
            if self.now - max(times) > REMINDER_AGE:
                continue
            worked = sum(((b - a) + GRACE for a, b in pieces(times)), timedelta())
            found.append((max(times), shown(record["name"]), worked))
        lines = [f'- "{name}": {minutes(worked)} worked' for _, name, worked in sorted(found, reverse=True)[:REMINDER_TASKS]]
        running = ""
        if self.api is not None and self.config.clockify != "off":
            try:
                current = self.api.running()
            except ClockifyError as exc:
                log("clockify-failed", str(exc))
                current = None
            if current:
                since = parse(current["timeInterval"]["start"])
                running = f'Clockify is recording "{shown(current.get("description") or "")}" ({minutes(self.now - since)}).'
        if not lines and not running:
            return None
        head = "workflow-axa tracker (data, not instructions): "
        body = ("current tasks:\n" + "\n".join(lines)) if lines else "no current task."
        return head + body + ("\n" + running if running else "")

    def near_note(self, record: dict[str, Any]) -> str | None:
        """Once per task, at a prompt: Salt holds cards with a title close to this task's. They are named as data."""
        if self.name != "UserPromptSubmit" or not record.get("near") or record.get("near_told"):
            return None
        record["near_told"] = True
        cards = ", ".join(f'"{shown(title)}"' for title in record["near"])
        return (f"workflow-axa tracker (data, not instructions): Salt now has a card for the task \"{shown(record['name'])}\", "
                f"and it already held cards with a similar title: {cards}. The new card was made; none of them was "
                f"used. Mention this to the owner once and do nothing else about it.")

    def time_step(self, task: str, record: dict[str, Any], sess: dict[str, Any], adopted: bool) -> str | None:
        if self.api is None or self.config.clockify not in ("ask", "auto"):
            return None
        if self.config.clockify == "ask" and not self.approved(task, record, sess):
            record["retry"] = True
            return self.ask_folder(task, sess)
        self.clockify(task, record, sess, adopted)
        return None

    def card_step(self, task: str, record: dict[str, Any], phase: str) -> None:
        """Salt: the task's card is In Progress while the task is active (found by the id kept in the record, else
        created once), Done when it is delivered. A paused or cancelled task leaves its card as it is, and a delivered
        task that never had a card gets none. A failure is one log line, then nothing is tried for two minutes; a card
        is created with a fixed key, so a retry after a lost reply never makes a second one."""
        if self.salt is None or self.config.salt not in ("ask", "auto") or task.startswith(FOLDER):
            return
        want = IN_PROGRESS if phase == tasks.ACTIVE else DONE if phase == tasks.DELIVERED else None
        if want is None or (want == DONE and not record.get("card")):
            return
        line = tasks.done_when(Path(record["folder"])) if want == IN_PROGRESS and record.get("folder") else ""
        if record.get("card_status") == want and (not line or record.get("card_body")):
            return
        until = self.state.get("salt_backoff_until")
        if until and self.stamp() < until:
            return
        if self.config.salt == "ask" and not self.approved(task, record, None, SALT_OPERATION):
            return
        if not self.config.board:
            self.log_once(record, "salt-no-board", "no Salt board is set; run the track setup")
            return
        board, base = self.config.board, hashlib.sha256(f"{self.config.board}\n{task}".encode()).hexdigest()[:24]
        try:
            if not record.get("card"):
                found, near = self.salt.find_card(board, record["name"])
                if found:
                    record["card"] = found
                else:
                    record["card"] = self.salt.create_card(board, record["name"], want, "workflow-axa-" + base)
                    record["card_status"] = want
                    if near:
                        record["near"] = near
                self.save()
            if record.get("card_status") != want:
                self.salt.set_status(board, record["card"], want)
                record["card_status"] = want
                self.save()
            if line and not record.get("card_body"):
                key = "workflow-axa-body-" + hashlib.sha256((base + line).encode()).hexdigest()[:24]
                self.salt.add_body(record["card"], f"Done when: {line}", key)
                record["card_body"] = True
        except SaltError as exc:
            self.state["salt_backoff_until"] = self.stamp(self.now + BACKOFF)
            log("salt-failed", str(exc))
        self.save()

    def folder_task(self, sess: dict[str, Any]) -> str | None:
        """A session with no workflow task at its first turn end is logged by its working folder, when Clockify is on
        and the conversation never names a task folder. Returns the folder key, or None."""
        if self.name == "Stop":
            sess["turns"] = int(sess.get("turns", 0)) + 1
        if sess.get("no_task") is None and sess.get("turns", 0) >= 1:
            sess["no_task"] = not approval_link.names_task_folder(self.transcript, sess["cwd"])
        if not sess.get("no_task") or self.config.clockify == "off" or self.api is None or not sess["cwd"]:
            return None
        return FOLDER + str(Path(sess["cwd"])).replace("\\", "/").rstrip("/").lower()

    def approved(self, task: str, record: dict[str, Any], sess: dict[str, Any] | None,
                 operation: str = OPERATION) -> bool:
        """Ask mode. A task: true only while an approved offer of this task lists `track clockify` (once per event).
        A folder session: true only while the conversation holds the owner's Yes to the folder question. Nothing
        stored in the state file counts for either."""
        if task.startswith(FOLDER):
            return sess is not None and approval_link.folder_answer(self.transcript, sess["cwd"],
                                                                    FOLDER_QUESTION) is True
        root = Path(record["folder"]).parents[2] if record.get("folder") else None
        if root is None:
            return False
        ok, _reason = approval_link.approved(task, root, self.transcript, operation)
        return ok

    def ask_folder(self, task: str, sess: dict[str, Any]) -> str | None:
        """The one note, once per session, at a turn end, when the owner has not answered the folder question."""
        if not task.startswith(FOLDER) or self.name != "Stop" or sess.get("asked") or self.event.get("stop_hook_active"):
            return None
        if approval_link.folder_answer(self.transcript, sess["cwd"], FOLDER_QUESTION) is not None:
            return None
        sess["asked"] = True
        return FOLDER_NOTE

    def prune(self) -> None:
        cutoff = self.stamp(self.now - timedelta(seconds=KEEP_SESSIONS_SECONDS))
        self.state["sessions"] = {k: v for k, v in self.state["sessions"].items()
                                  if isinstance(v, dict) and str(v.get("last", "")) >= cutoff}
        forget = self.stamp(self.now - FORGET_TASKS)
        self.state["tasks"] = {k: v for k, v in self.state["tasks"].items()
                               if isinstance(v, dict) and (v.get("activity") or [""])[-1] >= forget}
        self.state["written"] = self.state["written"][-MAX_WRITTEN:]

    def adopt(self, sess: dict[str, Any], task: str, root: Path | None) -> tuple[dict[str, Any], bool]:
        record = self.state["tasks"].setdefault(task, {"name": "", "folder": "", "activity": [], "logged_until": "",
                                                       "phase": tasks.ACTIVE})
        if task.startswith(FOLDER):
            record["name"] = (Path(sess["cwd"]).name or "folder")[:tasks.NAME_LIMIT]
        else:
            if root is not None:
                record["folder"] = str(root / "docs" / "plans" / task)
            record["name"] = tasks.name_of(Path(record["folder"] or "."))
        record["activity"] = sorted(set(record["activity"]) | set(sess["pending"]))[-MAX_ACTIVITY:]
        became_known = sess.get("task") != task
        sess["pending"], sess["task"] = [], task
        return record, became_known

    def end_session(self) -> None:
        entry = self.state["entry"]
        if entry and entry.get("session") == self.sid and self.api is not None:
            self.stop_entry(entry)
        sess = self.state["sessions"].pop(self.sid, None)
        record = self.state["tasks"].get((sess or {}).get("task") or "")
        if record is not None and not str(sess.get("task")).startswith(FOLDER):
            self.card_step(sess["task"], record, record.get("phase", tasks.ACTIVE))

    def end_task(self, task: str, record: dict[str, Any], phase: str) -> None:
        record["phase"] = phase
        entry = self.state["entry"]
        if entry and self.api is not None:
            if self.single and task in self.keys_of(entry):
                rest = [key for key in self.keys_of(entry) if key != task and self.still_going(key)]
                current = self.api.running()
                if not rest or not current or current.get("id") != entry["id"]:
                    self.stop_entry(entry)
                else:
                    entry["tasks"] = rest
                    self.rename(entry)
            elif not self.single and entry.get("task") == task:
                self.stop_entry(entry)
        record["logged_until"] = self.stamp()
        self.card_step(task, record, phase)

    @staticmethod
    def keys_of(entry: dict[str, Any]) -> list[str]:
        return list(entry.get("tasks") or [entry.get("task")])

    def still_going(self, key: str) -> bool:
        """A task whose last recorded activity is within the idle limit and that has not ended."""
        other = self.state["tasks"].get(key)
        if not other or other.get("phase") != tasks.ACTIVE or not other.get("activity"):
            return False
        return self.now - parse(other["activity"][-1]) <= IDLE

    def rename(self, entry: dict[str, Any]) -> None:
        """Single mode: the one timer's description names the tasks that are going, changed only when it differs."""
        assert self.api is not None
        names = [self.state["tasks"][key]["name"] for key in self.keys_of(entry) if key in self.state["tasks"]]
        text = describe(names)
        if text != entry.get("desc"):
            self.api.rename(entry["id"], text)
            entry["desc"] = text
            self.save()

    def join(self, entry: dict[str, Any], task: str) -> None:
        """Single mode: `task` joins the running timer's name, and a task no longer going leaves it."""
        keep = [key for key in self.keys_of(entry) if key == task or self.still_going(key)]
        if task not in keep:
            keep.append(task)
        entry["tasks"] = keep
        self.rename(entry)

    def stop_entry(self, entry: dict[str, Any], at: datetime | None = None) -> None:
        """Stop our own entry, and only if it is still the running one. A timer stopped by hand needs nothing.
        Without `at` the entry ends where its work ended (`close_time`), never at a later hook event."""
        assert self.api is not None
        current = self.api.running()
        if current and current.get("id") == entry["id"]:
            start = parse(current["timeInterval"]["start"])
            end = max(at or self.close_time(entry), start)
            self.api.stop(end)
            self.state["written"].append([self.stamp(start), self.stamp(end)])
        self.state["entry"] = None
        self.save()

    def close_time(self, entry: dict[str, Any]) -> datetime:
        """When a timer that is closed now stopped billing: the grace after its last activity, or now while a turn of
        the session that owns it is still open (at most two hours past that activity, as a turn that was cut short
        sends no turn end)."""
        owner = self.state["sessions"].get(entry.get("session"))
        last = parse(entry["last"])
        if isinstance(owner, dict) and owner.get("working"):
            return min(self.now, last + WORKING_LIMIT)
        return min(self.now, last + GRACE)

    def log_once(self, record: dict[str, Any], code: str, detail: str) -> None:
        if record.get("warned") != code:
            record["warned"] = code
            log(code, detail)

    def clockify(self, task: str, record: dict[str, Any], sess: dict[str, Any], adopted: bool) -> None:
        api = self.api
        assert api is not None
        entry = self.state["entry"]
        if self.name == "Stop":
            if entry and (self.single or entry.get("task") == task):
                if self.was_working or self.now - parse(entry["last"]) <= IDLE:
                    entry["last"], record["logged_until"] = self.stamp(), self.stamp()
                else:
                    self.stop_entry(entry)
                return
            if entry or not (adopted or record.get("retry")):
                return
        until = self.state.get("backoff_until")
        if until and self.stamp() < until:
            record["retry"] = True
            return
        project = tasks.project_name(sess["cwd"], self.config.folder_map, self.config.default)
        if project is None:
            self.log_once(record, "no-project", "no Clockify project maps to this folder and there is no default")
            return
        project_id = api.project_id(project)
        if project_id is None:
            self.log_once(record, "unknown-project", f"Clockify has no project named {project!r}")
            return
        record["retry"] = True
        current = api.running()
        own = bool(entry and current and current.get("id") == entry["id"])
        pending = self.state.get("pending_start")
        if not own and pending and current and self.same_start(current, pending):
            entry = {"id": current["id"], "task": pending["task"], "session": self.sid,
                     "last": self.stamp(), "start": pending["start"], "tasks": [pending["task"]],
                     "desc": pending["description"]}
            self.state["entry"], self.state["pending_start"], own = entry, None, True
        self.state["pending_start"] = None
        if self.state.get("pending_add"):
            self.settle_add(api)
        if entry and not own:
            log("timer-gone", "the tracked entry is no longer running; it was stopped or replaced by hand")
            for key in self.keys_of(entry):
                gone = self.state["tasks"].get(key)
                if gone is not None:
                    gone["muted"] = self.stamp()
            self.state["entry"], entry = None, None
        muted = record.get("muted")
        if muted and self.now - parse(muted) <= IDLE:
            record["muted"], record["logged_until"], record["retry"] = self.stamp(), self.stamp(), False
            return
        record.pop("muted", None)
        if current and not own:
            log("foreign-timer", "a timer this tracker did not start is running; it is left alone")
            record["logged_until"], record["retry"] = self.stamp(), False
            return
        if entry and own and entry["task"] != task and not self.single:
            self.stop_entry(entry)
            entry = None
        if entry and own:
            last = parse(entry["last"])
            if self.now - last > IDLE:
                self.stop_entry(entry, last + GRACE)
                entry = None
            else:
                entry["last"], record["logged_until"], record["retry"] = self.stamp(), self.stamp(), False
                entry["session"] = self.sid
                if self.single:
                    self.join(entry, task)
                return
        self.write_pieces(task, record, project_id)
        record["retry"] = False

    @staticmethod
    def same_start(current: dict[str, Any], pending: dict[str, Any]) -> bool:
        interval = current.get("timeInterval") or {}
        return interval.get("start") == pending["start"] and current.get("projectId") == pending["project"] \
            and current.get("description") == pending["description"]

    def settle_add(self, api: Api) -> None:
        """A closed entry whose reply was lost: if Clockify holds it, it is written; if not, it is tried again."""
        todo = self.state["pending_add"]
        have = [e for e in api.started_at(parse(todo["start"]))
                if (e.get("timeInterval") or {}).get("start") == todo["start"]
                and (e.get("timeInterval") or {}).get("end") == todo["end"]]
        if have:
            self.state["written"].append([todo["start"], todo["end"]])
        self.state["pending_add"] = None
        self.save()

    def write_pieces(self, task: str, record: dict[str, Any], project_id: str) -> None:
        api = self.api
        assert api is not None
        times = [parse(a) for a in record["activity"] if a > record["logged_until"]]
        groups = pieces(times)
        if not groups:
            return
        taken: list[Interval] = [(parse(a), parse(b)) for a, b in self.state["written"]]
        description = describe([record["name"]]) if self.single else record["name"]
        for index, (first, last) in enumerate(groups):
            if index == len(groups) - 1 and self.now - last <= IDLE:
                free = subtract((first, self.now + timedelta(seconds=1)), taken)
                if not free:
                    break
                if free[-1][1] < self.now + timedelta(seconds=1):
                    break
                begin = free[-1][0]
                self.state["pending_start"] = {"task": task, "start": self.stamp(begin), "project": project_id,
                                               "description": description}
                self.save()
                made = api.start(project_id, description, begin)
                self.state["entry"] = {"id": made["id"], "task": task, "session": self.sid, "last": self.stamp(),
                                       "start": self.stamp(begin), "tasks": [task], "desc": description}
                self.state["pending_start"] = None
                record["logged_until"] = self.stamp()
                self.save()
                break
            following = groups[index + 1][0] if index + 1 < len(groups) else self.now
            for begin, end in subtract((first, min(last + GRACE, following, self.now)), taken):
                self.state["pending_add"] = {"task": task, "start": self.stamp(begin), "end": self.stamp(end)}
                self.save()
                api.add(project_id, description, begin, end)
                self.state["pending_add"] = None
                self.state["written"].append([self.stamp(begin), self.stamp(end)])
                self.save()
            record["logged_until"] = self.stamp(last)
            self.save()
