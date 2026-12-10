"""Places: path spelling, containment and the project folder (C-SAFE-3).

`canonical` is the one comparison key of a place (every Windows spelling of a local path, `..` and links resolved);
`Project` is the cwd's worktree plus the other worktrees of the same repository. Moved from phase_gate.py (audit
2026-12, A1); the code is unchanged.
"""
from __future__ import annotations

import os
import posixpath
import re
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]  # hooks/
PACKAGE = HOOKS.parent  # the package root (skills/ beside hooks/)

RECORD = re.compile(r'(?:docs/plans|\.artifacts)(?:/|$)', re.I)

SPAR_RECORD = re.compile(r'docs/spar/[^/]+/SPAR\.md$', re.I)


def plain_file(path: str) -> bool:
    """The path reaches the file it names: no link on the way, and the file isn't hard-linked to another name."""
    try:
        if key(slash(os.path.realpath(path))) != key(long_name(slash(os.path.abspath(path)))):
            return False
        return not os.path.exists(path) or os.stat(path).st_nlink <= 1
    except (OSError, ValueError):
        return False


def slash(path: str) -> str:
    return path.replace('\\', '/')


LOCAL_SHARE = re.compile(r'^//([^/]+)/([a-zA-Z])\$(?=/|$)')

_LOCAL_HOSTS: set[str] = set()


def local_hosts() -> set[str]:
    if not _LOCAL_HOSTS:
        _LOCAL_HOSTS.update({'localhost', '127.0.0.1', '::1', '[::1]', '0:0:0:0:0:0:0:1'})
        try:
            import socket
            _LOCAL_HOSTS.add(socket.gethostname().lower())
        except (OSError, ImportError):
            pass
    return _LOCAL_HOSTS


def plain_unc(path: str) -> str:
    """R2 (audit 2026-12): Windows spellings of a local path as its plain drive path, forward slashes. \\\\?\\D:\\x,
    \\\\.\\D:\\x, \\\\?\\UNC\\localhost\\D$\\x, \\\\localhost\\D$\\x, \\\\127.0.0.1\\D$\\x and this machine's name all
    name D:/x, so no spelling of a project file reads as outside the project."""
    p = slash(path)
    if p[:8].upper() in ('//?/UNC/', '//./UNC/'):
        p = '//' + p[8:]
    elif p.startswith(('//?/', '//./')):
        p = p[4:]
    found = LOCAL_SHARE.match(p)
    if found and found.group(1).lower() in local_hosts():
        p = found.group(2) + ':' + (p[found.end():] or '/')
    return p


def canonical(path: str) -> str:
    """The comparison key of a place as it really lands: the plain spelling (plain_unc), `..` resolved, links
    followed (realpath), case folded. Every containment check compares these (R2)."""
    p = absolute(path, '')
    if not is_absolute(p) or (re.match(r'^[a-zA-Z]:', p) and os.name != 'nt'):
        return key(p)
    try:
        real = plain_unc(os.path.realpath(p))
    except (OSError, ValueError):
        real = p
    return key(slash(os.path.normcase(real)))


def absolute(path: str, base: str) -> str:
    """Forward-slash absolute path with `.` and `..` resolved; Git Bash /d/x becomes d:/x; the Windows spellings of
    plain_unc become the drive path. Relative stays relative when there is no base."""
    p = plain_unc(path.strip())
    if p.startswith('~'):
        p = slash(str(Path.home())) + p[1:]
    p = re.sub(r'^/([a-zA-Z])(?=/|$)', r'\1:', p)
    if not re.match(r'^(?:[a-zA-Z]:|/)', p) and base:
        p = absolute(base, '').rstrip('/') + '/' + p
    drive = ''
    found = re.match(r'^([a-zA-Z]:)(.*)$', p)
    if found:
        drive, p = found.group(1), found.group(2) or '/'
    return long_name(drive + posixpath.normpath(p))


def long_name(path: str) -> str:
    """A Windows path with its 8.3 short names (C:/Users/RUNNER~1) spelled out, so a short and a long spelling of
    one folder compare equal; realpath and Git report the long one. Only the part that exists can be expanded; the
    rest is kept as written. Elsewhere, and for any path without `~`, the path is returned unchanged."""
    if os.name != 'nt' or '~' not in path or not re.match(r'^[a-zA-Z]:/', path):
        return path
    head, rest = path, ''
    while head and not os.path.exists(head):
        head, _, name = head.rpartition('/')
        rest = '/' + name + rest
        if not head.count('/'):
            return path
    import ctypes  # only reached for a path with a short name, so the usual call pays nothing
    buffer = ctypes.create_unicode_buffer(32768)
    size = ctypes.windll.kernel32.GetLongPathNameW(head, buffer, len(buffer))  # type: ignore[attr-defined]
    return slash(buffer.value) + rest if 0 < size < len(buffer) else path


def key(path: str) -> str:
    return path.rstrip('/').lower()


def under(path: str, root: str) -> bool:
    k, r = key(path), key(root)
    return bool(r) and (k == r or k.startswith(r + '/'))


def relative(path: str, root: str | None) -> str:
    return path[len(root.rstrip('/')):].lstrip('/') if root and under(path, root) else path


def is_absolute(path: str) -> bool:
    return bool(re.match(r'^(?:[a-zA-Z]:|[/\\])', path))


def worktree(path: str) -> str | None:
    """The nearest folder at or above the path that holds `.git` (a folder, or a linked worktree's file)."""
    if not is_absolute(path):
        return None
    full = absolute(path, '')
    if re.match(r'^[a-zA-Z]:', full) and os.name != 'nt':
        return None  # a Windows path on POSIX names no folder here; pathlib would read it as relative to the cwd
    parts = full.rstrip('/').split('/')  # parsed as text, so no parent is ever "." or the process folder
    for end in range(len(parts), 0, -1):
        folder = '/'.join(parts[:end])
        try:
            if os.path.exists(folder + '/.git'):
                return folder if folder and not folder.endswith(':') else folder + '/'
        except (OSError, ValueError):
            return None
    return None


def common_dir(root: str | None) -> str | None:
    """The repository's shared git folder, so two worktrees of one repository compare equal."""
    if not root:
        return None
    git = Path(root) / '.git'
    if git.is_dir():
        return key(slash(str(git)))
    try:
        found = re.match(r'\s*gitdir:\s*(.+?)\s*$', git.read_text(encoding='utf-8', errors='replace'))
    except OSError:
        return None
    if not found:
        return None
    gitdir = absolute(found.group(1), root)
    try:
        return key(absolute((Path(gitdir) / 'commondir').read_text(encoding='utf-8').strip(), gitdir))
    except OSError:
        pass
    parts = gitdir.rstrip('/').split('/')
    return key('/'.join(parts[:-2])) if len(parts) > 2 and parts[-2] == 'worktrees' else key(gitdir)


class Project:
    """The project folder: the cwd's worktree (or the cwd), plus the other worktrees of the same repository."""

    def __init__(self, cwd: str) -> None:
        self.cwd = absolute(cwd, '') if cwd else ''
        self.root = (worktree(self.cwd) or self.cwd) if self.cwd else ''
        self.common = common_dir(worktree(self.cwd)) if self.cwd else None

    def contains(self, path: str) -> bool:
        if not is_absolute(path):
            return True  # relative with no cwd: inside the project
        path = absolute(path, '')
        if self.root and (under(path, self.root) or under(canonical(path), self.real_root())):
            return True
        tree = worktree(path)
        return bool(tree and self.common and common_dir(tree) == self.common)

    def real_root(self) -> str:
        if not hasattr(self, '_real_root'):
            self._real_root = canonical(self.root) if self.root else ''
        return self._real_root

    def reaches(self, path: str) -> bool:
        """Inside the project, or a folder that holds it (deleting or moving that folder takes the project along)."""
        if self.contains(path):
            return True
        return bool(self.root) and is_absolute(path) and (under(self.root, absolute(path, ''))
                                                          or under(self.real_root(), canonical(path)))

    def root_of(self, path: str) -> str:
        return worktree(path) or self.root

    def is_record(self, path: str) -> bool:
        """Task records and output of the target's worktree. V2: a disposable fixture repository (its own `.git`) in
        the project's own .artifacts folder is output too; a linked worktree of this repository there is not."""
        tree = self.root_of(path)
        if RECORD.match(relative(path, tree)):
            return True
        if SPAR_RECORD.match(relative(path, tree)):
            return plain_file(path)
        return (bool(self.root) and key(tree) != key(self.root) and under(path, self.root)
                and bool(re.match(r'\.artifacts(?:/|$)', relative(path, self.root), re.I))
                and not (self.common and common_dir(tree) == self.common))
