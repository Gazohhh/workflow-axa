"""One writer at a time: a lock file created exclusively and holding its owner's token.

Shared by record.py (task records) and ../../workflow-deliver/scripts/completion_check.py (completion.json); both
load this file by path, so it needs no package. Python standard library only.

  acquire(lock, token, stale_after=None, wait=0.0, on_takeover=None)   create the lock or raise Busy
  release(lock, token)                                                  delete the lock only while it holds token

Windows refuses to delete or rename a file while another process has it open (a sharing violation), and refuses to
open a file whose deletion is still pending. Both are PermissionError there and last only as long as the other
process's read. Every step here retries them with a short backoff instead of giving up, so a writer that releases
while a rival is reading the lock still deletes it. On other systems a PermissionError is real and is raised.

A lock older than `stale_after` seconds is taken over by renaming it aside in one step and checking that the moved
file is the one that was inspected; a rival's newer lock moved by mistake is put back and the caller gets Busy.
"""
from __future__ import annotations

import contextlib
import os
import pathlib
import secrets
import time

TRANSIENT_TRIES = 40         # about 2 s in all: far longer than a rival's read of a one-line file
TRANSIENT_DELAY = 0.002      # first pause; doubles up to TRANSIENT_MAX_DELAY
TRANSIENT_MAX_DELAY = 0.1
POLL = 0.05                  # pause between attempts while waiting for a busy lock


class Busy(Exception):
    """The lock is held by another writer. age: seconds since it was written, or None when unknown."""

    def __init__(self, age: float | None = None):
        super().__init__('busy' if age is None else f'busy ({age:.0f}s old)')
        self.age = age


def new_token() -> bytes:
    return f'pid {os.getpid()} {secrets.token_hex(8)}\n'.encode()


def transient(exc: OSError) -> bool:
    """A Windows sharing violation, lock violation or pending delete: gone once the other handle closes."""
    return os.name == 'nt' and isinstance(exc, PermissionError)


def retrying(step, *args):
    """Run step(*args), retrying transient errors with a short backoff; the last error is raised."""
    delay = TRANSIENT_DELAY
    for attempt in range(TRANSIENT_TRIES):
        try:
            return step(*args)
        except OSError as exc:
            if not transient(exc) or attempt == TRANSIENT_TRIES - 1:
                raise
        time.sleep(delay)
        delay = min(delay * 2, TRANSIENT_MAX_DELAY)


def _create(lock: pathlib.Path, token: bytes) -> bool:
    """Create the lock with our token; False when it exists. Written with os.write, never Path.write_bytes."""
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0))
    except FileExistsError:
        return False
    try:
        view = memoryview(token)
        while view:
            view = view[os.write(fd, view):]
    finally:
        os.close(fd)
    return True


def _inspect(lock: pathlib.Path) -> tuple[bytes, float] | None:
    """The lock's bytes and age, or None when it is gone."""
    try:
        return lock.read_bytes(), time.time() - lock.stat().st_mtime
    except FileNotFoundError:
        return None


def acquire(lock: pathlib.Path, token: bytes, stale_after: float | None = None, wait: float = 0.0,
            on_takeover=None) -> None:
    """Create `lock` holding `token`. Raise Busy when another writer holds it after `wait` seconds.

    With stale_after, a lock at least that old is taken over once (on_takeover(age) is called after the takeover).
    A lock released between our create and our look is retried once even without a wait."""
    deadline = time.monotonic() + wait
    gone_retries = 1
    took_over = False
    while True:
        try:
            created = retrying(_create, lock, token)
        except PermissionError as exc:
            if not transient(exc):
                raise
            created = False  # a deletion still pending after the retries: treat it as held
        if created:
            return
        try:
            seen = retrying(_inspect, lock)
        except PermissionError as exc:
            if not transient(exc):
                raise
            seen = (None, None)
        if seen is None:  # released meanwhile
            if gone_retries > 0 or time.monotonic() < deadline:
                gone_retries -= 1
                continue
            raise Busy()
        data, age = seen
        if data is None or stale_after is None or took_over or age < stale_after:
            if time.monotonic() < deadline:
                time.sleep(POLL)
                continue
            raise Busy(age)
        take_over_stale(lock, data, token)
        took_over = True
        if on_takeover:
            on_takeover(age)


def take_over_stale(lock: pathlib.Path, seen: bytes, token: bytes) -> None:
    """Move a stale lock aside in one step (a rename), then check that it was the stale one we inspected."""
    aside = lock.with_name(f'{lock.name}.stale-{token.split()[-1].decode()}')
    try:
        retrying(os.rename, lock, aside)
    except FileNotFoundError:
        return  # someone released or moved it; just try to create ours
    if retrying(aside.read_bytes) == seen:
        _unlink(aside)
        return
    # A rival replaced the stale lock after our check: we moved a live lock. Put it back and give way.
    try:
        retrying(os.link, aside, lock)  # exclusive: never overwrites a newer lock
    except FileExistsError:
        pass
    except OSError:  # no hard links on this file system
        with contextlib.suppress(OSError):
            retrying(os.rename, aside, lock)
    _unlink(aside)
    raise Busy()


def _unlink(path: pathlib.Path) -> None:
    with contextlib.suppress(FileNotFoundError):
        retrying(path.unlink)


def release(lock: pathlib.Path, token: bytes) -> bool:
    """Delete the lock only while it still holds our token (never one another writer took over).

    Returns True when ours was deleted or already gone, False when it is another writer's or could not be
    deleted (a persistent error: the caller's work is done, so it is reported, not raised)."""
    try:
        if retrying(lock.read_bytes) != token:
            return False
        retrying(lock.unlink)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


@contextlib.contextmanager
def held(lock: pathlib.Path, stale_after: float | None = None, wait: float = 0.0, on_takeover=None):
    """Hold the lock for the body of a with statement. Yields our token."""
    token = new_token()
    acquire(lock, token, stale_after=stale_after, wait=wait, on_takeover=on_takeover)
    try:
        yield token
    finally:
        release(lock, token)
