"""The tracker's state file and its lock. The file holds times and ids only: never a prompt, a key or a token."""
from __future__ import annotations

import contextlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Iterator

STALE_LOCK_SECONDS = 30.0
LOCK_WAIT_SECONDS = 3.0
KEEP_SESSIONS_SECONDS = 7 * 86400
MAX_ACTIVITY = 2000
MAX_PENDING = 200
MAX_WRITTEN = 200


class LockBusy(Exception):
    """The state lock stayed taken for the whole wait."""


def empty() -> dict[str, Any]:
    return {"v": 1, "entry": None, "pending_start": None, "backoff_until": None, "written": [], "tasks": {},
            "sessions": {}}


def usable(data: Any) -> bool:
    return (isinstance(data, dict) and data.get("v") == 1 and isinstance(data.get("tasks"), dict)
            and isinstance(data.get("sessions"), dict) and isinstance(data.get("written"), list)
            and (data.get("entry") is None or isinstance(data.get("entry"), dict))
            and (data.get("pending_start") is None or isinstance(data.get("pending_start"), dict)))


class Store:
    """One folder, one state.json, one lock file. Every change of the state happens inside `locked()`."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.path = folder / "state.json"
        self.lock_path = folder / "state.lock"

    @contextlib.contextmanager
    def locked(self, wait: float = LOCK_WAIT_SECONDS) -> Iterator[None]:
        self.folder.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + wait
        while True:
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.close(fd)
                break
            except FileExistsError:
                try:
                    if time.time() - self.lock_path.stat().st_mtime > STALE_LOCK_SECONDS:
                        self.lock_path.unlink()
                        continue
                except OSError:
                    continue
                if time.monotonic() >= deadline:
                    raise LockBusy(str(self.lock_path.name)) from None
                time.sleep(0.05)
        try:
            yield
        finally:
            with contextlib.suppress(OSError):
                self.lock_path.unlink()

    def load(self) -> dict[str, Any]:
        """The saved state, or a fresh one when the file is missing or damaged (never raises)."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError):
            return empty()
        return data if usable(data) else empty()

    def save(self, data: dict[str, Any]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=self.folder, prefix=".state-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
                stream.write(json.dumps(data, indent=1) + "\n")
            os.replace(name, self.path)
            name = ""
        finally:
            if name and os.path.exists(name):
                os.unlink(name)

    def read_json(self, name: str, default: Any) -> Any:
        try:
            return json.loads((self.folder / name).read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError):
            return default

    def write_json(self, name: str, data: Any) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.folder, prefix=".cache-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
                stream.write(json.dumps(data))
            os.replace(temp, self.folder / name)
            temp = ""
        finally:
            if temp and os.path.exists(temp):
                os.unlink(temp)
