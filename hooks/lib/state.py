"""The hooks' own state: the signed transcript cache, the per-user signing key and the hook log (C-SAFE-4, C-SAFE-6).

Moved from phase_gate.py (audit 2026-12, A1). Tests point WORKFLOW_AXA_GATE_CACHE at their own folder, or patch
`lib.state.CACHE_DIR` and clear `lib.state._HOOK_KEY`.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from .paths import HOOKS


# One small state file per transcript; files unused for CACHE_DAYS are removed when the hook writes (tests point
# WORKFLOW_AXA_GATE_CACHE at their own temporary folder). R3 (audit 2026-12): every cache file is signed with a
# per-user key (hook_key) and checked on load; an unsigned, forged, malformed or other-version entry is discarded and
# rebuilt from the transcript, never trusted. approval.py refuses writes into the cache folder, the key and the log.
CACHE_DIR = Path(os.environ.get('WORKFLOW_AXA_GATE_CACHE') or Path(tempfile.gettempdir()) / 'workflow-axa-gate')

DEFAULT_CACHE_DIR = Path(tempfile.gettempdir()) / 'workflow-axa-gate'

CACHE_DAYS = 14

HOOK_SOURCES = ('phase_gate.py', 'approval.py', 'read_evidence.py', 'lib/__init__.py', 'lib/types.py',
                'lib/paths.py', 'lib/state.py', 'lib/commands.py', 'lib/shell.py', 'lib/transcript.py', 'lib/session.py',
                'lib/checks.py')

LOG_LIMIT = 1_000_000  # bytes; the log then moves to hook.log.1

_SOURCE_VERSION: list[str] = []

_HOOK_KEY: list[bytes | None] = []


def source_version() -> str:
    """A3: the cache version is the hash of the hook sources, read once per process, so a changed parser never reads
    a cache an older one wrote (no hand-bumped version)."""
    if not _SOURCE_VERSION:
        h = hashlib.sha256()
        here = HOOKS
        for name in HOOK_SOURCES + ('../skills/workflow/scripts/offers.py',):
            try:
                h.update((here / name).read_bytes())
            except OSError:
                h.update(b'missing ' + name.encode())
        _SOURCE_VERSION.append(h.hexdigest()[:16])
    return _SOURCE_VERSION[0]


def axa_home() -> Path:
    """The machine folder of the hook key and log: $WORKFLOW_AXA_HOME, else a folder in an overridden gate cache
    (tests and staged candidates), else ~/.workflow-axa."""
    if os.environ.get('WORKFLOW_AXA_HOME'):
        return Path(os.environ['WORKFLOW_AXA_HOME'])
    if os.environ.get('WORKFLOW_AXA_GATE_CACHE') or CACHE_DIR != DEFAULT_CACHE_DIR:
        return CACHE_DIR / 'home'
    return Path.home() / '.workflow-axa'


def key_path() -> Path:
    return axa_home() / 'hook-key'


def log_path() -> Path:
    return Path(os.environ.get('WORKFLOW_AXA_HOOK_LOG') or axa_home() / 'hook.log')


def hook_key() -> bytes | None:
    """The per-user signing key, made on first use (32 random bytes, hex, readable only by the user where the system
    allows). None when it can't be read or made: nothing is cached then, only slower."""
    if _HOOK_KEY:
        return _HOOK_KEY[0]
    path, found = key_path(), None
    for _ in range(2):
        try:
            text = path.read_text(encoding='ascii').strip()
            found = bytes.fromhex(text) if re.fullmatch(r'[0-9a-f]{64}', text) else None
            if found is None:
                log_event('cache', '', 'error', 'key-invalid', detail=f'{path} is not a hook key; caching is off')
            break
        except FileNotFoundError:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(handle, 'w', encoding='ascii') as out:
                    out.write(os.urandom(32).hex())
            except FileExistsError:
                continue
            except OSError:
                break
        except (OSError, ValueError):
            break
    _HOOK_KEY.append(found)
    return found


def seal(name: str, value: Any) -> str | None:
    import hmac
    secret = hook_key()
    if secret is None:
        return None
    body = json.dumps(value)
    mark = hmac.new(secret, f'{name}\n{source_version()}\n{body}'.encode('utf-8'), hashlib.sha256).hexdigest()
    return f'{mark}\n{body}'


def unseal(name: str, text: str, valid: Callable[[Any], bool] | None = None) -> Any:
    """The value of a signed cache file, or None (logged) when its signature, version or shape is wrong."""
    import hmac
    secret = hook_key()
    if secret is None:
        return None
    mark, _, body = text.partition('\n')
    good = hmac.new(secret, f'{name}\n{source_version()}\n{body}'.encode('utf-8'), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(mark, good):
        log_event('cache', '', 'discarded', 'cache-unsigned', detail=f'{name}: missing or wrong signature')
        return None
    try:
        value = json.loads(body)
    except ValueError:
        value = None
    if value is None or (valid is not None and not valid(value)):
        log_event('cache', '', 'discarded', 'cache-malformed', detail=f'{name}: signed but malformed')
        return None
    return value


def read_cache(path: Path, valid: Callable[[Any], bool] | None = None) -> Any:
    try:
        text = path.read_text(encoding='utf-8')
    except (OSError, ValueError):
        return None
    return unseal(path.relative_to(CACHE_DIR).as_posix() if CACHE_DIR in path.parents else path.name, text, valid)


def write_cache(path: Path, value: Any) -> None:
    """Atomically, signed; old files of the same folder are removed after CACHE_DAYS. Failures only cost speed."""
    sealed = seal(path.relative_to(CACHE_DIR).as_posix() if CACHE_DIR in path.parents else path.name, value)
    if sealed is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(f'.{os.getpid()}.tmp')
        temp.write_text(sealed, encoding='utf-8')
        os.replace(temp, path)
        old = time.time() - CACHE_DAYS * 86400
        for stale in path.parent.glob('*.json'):
            if stale.stat().st_mtime < old:
                stale.unlink()
    except OSError:
        pass


def log_event(hook: str, tool: str, decision: str, code: str, error: BaseException | None = None,
              started: float | None = None, detail: str = '') -> None:
    """R5: one JSONL line per refusal or internal error (and discarded cache entries) in ~/.workflow-axa/hook.log
    (WORKFLOW_AXA_HOOK_LOG overrides it), moved to hook.log.1 past about 1 MB. Logging never fails the hook."""
    try:
        import datetime as dt
        path = log_path()
        entry: dict[str, str | int] = {'time': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), 'hook': hook, 'tool': tool,
                 'decision': decision, 'code': code}
        if error is not None:
            entry['error'] = f'{type(error).__name__}: {str(error)[:300]}'
        if detail:
            entry['detail'] = detail[:300]
        if started is not None:
            entry['ms'] = round((time.monotonic() - started) * 1000)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if path.stat().st_size > LOG_LIMIT:
                os.replace(path, path.with_name(path.name + '.1'))
        except FileNotFoundError:
            pass
        with open(path, 'a', encoding='utf-8') as out:
            out.write(json.dumps(entry) + '\n')
    except Exception:
        pass


def digest(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()
