"""The Clockify client. Every call spends one shared time budget (5 seconds a call, 12 seconds a hook run), follows no
redirect and sends the key only in the X-Api-Key header. Errors name the kind and the HTTP code, never the key."""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from urllib.parse import quote

from .state import Store

ISO = "%Y-%m-%dT%H:%M:%SZ"
CALL_SECONDS = 5.0
RUN_SECONDS = 12.0
PROJECTS_FRESH_SECONDS = 86400
UNKNOWN_PROJECT_RETRY_SECONDS = 600


class ClockifyError(Exception):
    """A call failed. `code` is the HTTP status, or 0 when there was no answer (down, slow, refused)."""

    def __init__(self, message: str, code: int = 0) -> None:
        super().__init__(message)
        self.code = code


class OutOfTime(ClockifyError):
    """The hook run's time budget is spent; the rest waits for the next event."""


class Budget:
    def __init__(self, total: float = RUN_SECONDS, per_call: float = CALL_SECONDS,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.total, self.per_call, self.clock = total, per_call, clock
        self.started = clock()

    def timeout(self) -> float:
        left = self.total - (self.clock() - self.started)
        if left < 0.5:
            raise OutOfTime("the run's time is spent")
        return min(self.per_call, left)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime(ISO)


def parse(text: str) -> datetime:
    return datetime.strptime(text, ISO).replace(tzinfo=timezone.utc)


class Clockify:
    def __init__(self, key: str, base: str, store: Store, budget: Budget) -> None:
        self._key = key
        self.base = base.rstrip("/")
        self.store = store
        self.budget = budget
        self.calls = 0
        self._opener = urllib.request.build_opener(NoRedirect)
        self._identity: dict[str, str] | None = None

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        timeout = self.budget.timeout()
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, method=method)
        request.add_header("X-Api-Key", self._key)
        request.add_header("Content-Type", "application/json")
        self.calls += 1
        try:
            with self._opener.open(request, timeout=timeout) as reply:
                raw = reply.read()
        except urllib.error.HTTPError as exc:
            raise ClockifyError(f"{method} {path.split('?')[0]}: HTTP {exc.code}", exc.code) from None
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise ClockifyError(f"{method} {path.split('?')[0]}: {type(exc).__name__}") from None
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            raise ClockifyError(f"{method} {path.split('?')[0]}: the reply was not JSON") from None

    def identity(self) -> dict[str, str]:
        if self._identity:
            return self._identity
        fingerprint = hashlib.sha256(self._key.encode("utf-8")).hexdigest()[:12]
        cached = self.store.read_json("identity.json", {})
        if not (isinstance(cached, dict) and cached.get("fp") == fingerprint and cached.get("workspace")
                and cached.get("user")):
            who = self.call("GET", "/user")
            cached = {"fp": fingerprint, "workspace": str(who["activeWorkspace"]), "user": str(who["id"])}
            self.store.write_json("identity.json", cached)
        self._identity = {"workspace": str(cached["workspace"]), "user": str(cached["user"])}
        return self._identity

    def workspace(self) -> str:
        return f"/workspaces/{quote(self.identity()['workspace'], safe='')}"

    def entries_path(self) -> str:
        return f"{self.workspace()}/user/{quote(self.identity()['user'], safe='')}/time-entries"

    def project_id(self, name: str) -> str | None:
        """A project's id by case-insensitive name. The project list is kept for a day; a name that is not in it is
        looked up again at most every ten minutes, so a typo never costs a call on every prompt."""
        cache = self.store.read_json("projects-cache.json", {})
        cache = cache if isinstance(cache, dict) and isinstance(cache.get("ids"), dict) else {}
        age = time.time() - float(cache.get("at", 0) or 0)
        unknown = name.lower() not in cache.get("ids", {})
        if not cache or age > PROJECTS_FRESH_SECONDS or (unknown and age > UNKNOWN_PROJECT_RETRY_SECONDS):
            projects = self.call("GET", f"{self.workspace()}/projects?page-size=200&archived=false") or []
            cache = {"at": time.time(), "ids": {str(p["name"]).lower(): str(p["id"]) for p in projects}}
            self.store.write_json("projects-cache.json", cache)
        found = cache["ids"].get(name.lower())
        return str(found) if found else None

    def project_names(self) -> list[str]:
        """The names of the workspace's projects, read fresh and not kept (for the setup check)."""
        projects = self.call("GET", f"{self.workspace()}/projects?page-size=200&archived=false") or []
        return [str(p["name"]) for p in projects]

    def project_map(self) -> dict[str, str]:
        """Project id to name, read fresh and not kept (for the recap)."""
        projects = self.call("GET", f"{self.workspace()}/projects?page-size=200&archived=false") or []
        return {str(p["id"]): str(p["name"]) for p in projects}

    def entries_between(self, start: datetime, end: datetime) -> list[dict[str, Any]]:
        """The person's entries that start from `start` until `end` (at most 500), read only."""
        window = f"start={stamp(start)}&end={stamp(end)}"
        return self.call("GET", f"{self.entries_path()}?{window}&page-size=500") or []

    def running(self) -> dict[str, Any] | None:
        found = self.call("GET", f"{self.entries_path()}?in-progress=true&page-size=1")
        return found[0] if found else None

    def start(self, project_id: str, description: str, at: datetime) -> dict[str, Any]:
        return self.call("POST", f"{self.workspace()}/time-entries",
                         {"start": stamp(at), "projectId": project_id, "description": description})

    def add(self, project_id: str, description: str, start: datetime, end: datetime) -> dict[str, Any]:
        return self.call("POST", f"{self.workspace()}/time-entries",
                         {"start": stamp(start), "end": stamp(end), "projectId": project_id,
                          "description": description})

    def stop(self, at: datetime) -> None:
        try:
            self.call("PATCH", self.entries_path(), {"end": stamp(at)})
        except ClockifyError as exc:
            if exc.code != 404:
                raise

    def started_at(self, start: datetime) -> list[dict[str, Any]]:
        """The person's entries that start within a minute after `start` (to find one whose reply was lost)."""
        window = f"start={stamp(start - timedelta(seconds=1))}&end={stamp(start + timedelta(minutes=1))}"
        return self.call("GET", f"{self.entries_path()}?{window}&page-size=50") or []

    def rename(self, entry_id: str, description: str) -> None:
        """Change only the description of one of our own entries. PUT replaces the whole entry, so every field is sent
        back, and `end` too when the entry has one, or a stopped entry would start running."""
        path = f"{self.workspace()}/time-entries/{quote(entry_id, safe='')}"
        entry = self.call("GET", path)
        interval = entry["timeInterval"]
        body: dict[str, Any] = {"start": interval["start"], "description": description,
                                "projectId": entry.get("projectId"), "billable": entry.get("billable", False),
                                "taskId": entry.get("taskId"), "tagIds": entry.get("tagIds") or []}
        if interval.get("end"):
            body["end"] = interval["end"]
        self.call("PUT", path, body)
