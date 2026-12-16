"""The checks both hooks keep that are not about approval: bulk deletes, unplaceable writes, folders holding the
project, package installs, the required reads (report guides and project-declared reads) and the style cues.

Moved from phase_gate.py (audit 2026-12, A1); the checks are unchanged.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from .paths import HOOKS, PACKAGE, Project, absolute, is_absolute, key, relative, worktree
from .session import scan
from .shell import DELETING, MOVING, SHELLS, git_clean_called, report_operation


def _is_junction(path: Path) -> bool:
    """A Windows junction. Path.is_junction is Python 3.12+; before it, read the reparse tag from lstat."""
    if hasattr(path, 'is_junction'):
        return bool(path.is_junction())
    try:
        return getattr(os.lstat(path), 'st_reparse_tag', 0) == getattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', -1)
    except OSError:
        return False


def bulk_delete(event: dict[str, Any], targets: list[tuple[str, str, str]], project: Project) -> str | None:
    """T3 of 2026-11-12 (owner Q9 a): git clean, deleting the .artifacts folder itself and wildcard deletes under it.
    Named files and folders under .artifacts stay deletable (ARTIFACTS.md cleanup)."""
    command = str((event.get('tool_input') or {}).get('command', '')) if event.get('tool_name') in SHELLS else ''
    if command and git_clean_called(command, event.get('tool_name') == 'PowerShell'):
        return ('workflow-axa: `git clean` deletes untracked and ignored output in bulk, including .artifacts. '
                'Delete named files instead (ARTIFACTS.md); `git clean -n` only lists them.')
    for kind, where, label in targets:
        if kind != 'path' or DELETING not in label:
            continue
        rel = relative(where, project.root_of(where)).rstrip('/')
        if key(rel) == '.artifacts' or (key(rel).startswith('.artifacts/') and re.search(r'[*?\[]', rel)):
            return (f'workflow-axa: {label} deletes the .artifacts folder or a wildcard set of files in it. Delete named '
                    'files or folders instead, after the ownership checks in ARTIFACTS.md.')
    return None


def checkpoint(plan: str) -> str:
    # Any heading level and suffix: Altinstar used `### Current checkpoint (D4)` (E2 of 2026-11-12). The section ends
    # at the next heading of the same or a higher level.
    found = re.search(r'^(#{1,6})[ \t]+Current checkpoint\b[^\n]*$', plan, re.M | re.I)
    if not found:
        return plan
    end = re.compile(r'^#{1,%d}[ \t]' % len(found.group(1)), re.M).search(plan, found.end())
    return plan[found.end():end.start() if end else len(plan)]


REPORT_GUIDES = ('codebase-map/TASK-REPORT.md', 'workflow/WRITING.md', 'codebase-map/FLOWCHART-DESIGN.md',
                 'workflow/WRITING-FOR-REVIEW.md')

UI_GUIDE = 'codebase-map/UI-FLOW.md'


def unread_report_guides(path: Path, reads: ReadEvidence | None = None) -> list[str]:
    """Report guides not read whole in this context, when specify or deliver loaded (round v3: in all four
    worktrees the report was rendered before its writing rules were read). Reuses plain_reply's read test.
    A guide the read-evidence phase table does not list (speed 2.10) is checked against the same whole reads."""
    found = (reads or ReadEvidence(str(path))).get()
    missing = evidence_library().unread_files(path, found)
    wanted = REPORT_GUIDES + (UI_GUIDE,)
    phases = ('workflow-specify', 'workflow-deliver')
    unread = {rel for phase in phases for rel in missing.get(phase, ()) if rel in wanted}
    if set(phases) & set(found['loaded']):
        # Only the loaded phases' own lists: a guide another (unloaded) phase lists is still checked here.
        listed = {rel for phase in phases if phase in found['loaded']
                  for rel in evidence_library().phase_reads_table()[0][phase]}
        opened = '\n'.join(found['inputs']).splitlines()
        unread |= {rel for rel in REPORT_GUIDES if rel not in listed
                   and not any(name == rel or name.endswith('/' + rel) for name in opened)}
    return sorted(unread)


_REPLY: ModuleType | None = None


def reply_module() -> ModuleType:
    """read_evidence.py (the read-evidence library; plain_reply.py until T20), loaded once per hook process."""
    global _REPLY
    if _REPLY is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location('read_evidence', HOOKS / 'read_evidence.py')
        if spec is None or spec.loader is None:
            raise ImportError('No loader for the workflow helper')
        _REPLY = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_REPLY)
    return _REPLY


def evidence_library() -> ModuleType:
    """read_evidence.py, or EvidenceUnavailable when it is missing or broken: a load failure is never mistaken for an
    unreadable transcript (T20 review)."""
    global _REPLY
    try:
        return reply_module()
    except (OSError, SyntaxError, ImportError, AttributeError) as error:
        _REPLY = None
        raise EvidenceUnavailable(f'{type(error).__name__}: {error}') from None


class EvidenceUnavailable(Exception):
    """read_evidence.py could not be loaded or its scan failed on an unexpected entry. Since T20 the required-read
    checks fail closed on it."""


class ReadEvidence:
    """One plain_reply.scan_reads pass per hook event, shared by the report-guide and declared-read checks.
    A read error is remembered and raised again to each caller: OSError/ValueError for a transcript that cannot be
    read (unchanged), EvidenceUnavailable for a broken read_evidence.py or a scan error."""

    def __init__(self, transcript: str) -> None:
        self.path = Path(transcript)
        self.result: dict[str, Any] | None = None
        self.error: Exception | None = None

    def get(self) -> dict[str, Any]:
        if self.result is None and self.error is None:
            try:
                library = evidence_library()
            except EvidenceUnavailable as error:
                self.error = error
                raise
            try:
                # The gate's own checks keep the old rule: any whole read of a phase SKILL.md loads it (H2 rework).
                self.result = library.scan_reads(self.path, entry_required=False)
            except (OSError, ValueError) as error:
                self.error = error
            except (SyntaxError, ImportError, AttributeError, KeyError, TypeError) as error:
                self.error = EvidenceUnavailable(f'{type(error).__name__}: {error}')
        if self.error is not None:
            raise self.error
        if self.result is None:
            raise EvidenceUnavailable('Missing read evidence')
        return self.result


DECLARED_PHASES = {'specify': 'workflow-specify', 'execute': 'workflow-execute', 'deliver': 'workflow-deliver'}

ROOT_RULES = ('AGENTS.md', 'CLAUDE.md')

FENCE = re.compile(r'^\s*(`{3,}|~{3,})')  # at any indentation, including inside list items


def required_reads_module() -> ModuleType:
    """skills/rule-maker/scripts/required_reads.py: the one parser of the declaration grammar (G3)."""
    name = 'workflow_axa_required_reads'
    if name not in sys.modules:
        script = PACKAGE / 'skills' / 'rule-maker' / 'scripts' / 'required_reads.py'
        spec = importlib.util.spec_from_file_location(name, script)
        if spec is None or spec.loader is None:
            raise ImportError('No loader for the workflow helper')
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # dataclasses look their module up while the file runs
        spec.loader.exec_module(module)
    return sys.modules[name]


class DeclarationError(ValueError):
    """A root rule file that exists cannot be read, or one of its required-read declarations is malformed."""


def outside_fences(text: str) -> str:
    """The text without fenced code blocks and inline code spans, where declarations are only examples."""
    kept, fence = [], ''
    for line in text.splitlines():
        found = FENCE.match(line)
        if fence:
            if found and found.group(1)[0] == fence[0] and len(found.group(1)) >= len(fence) \
                    and not line.strip()[len(found.group(1)):].strip():
                fence = ''
            kept.append('')
            continue
        if found:
            fence = found.group(1)
            kept.append('')
            continue
        kept.append(re.sub(r'`[^`\n]*`', '', line))
    return '\n'.join(kept)


def declared_path(raw: str, root: str, source: str) -> str:
    """A literal project-root-relative path to an existing regular file, or DeclarationError. No globs, URLs,
    absolute, dot or linked parts."""
    parts = raw.split('/')
    if raw != raw.strip() or '\\' in raw or re.search(r'[*?\[\]{}]', raw) or re.match(r'^[A-Za-z][\w+.-]*:', raw) \
            or raw.startswith(('/', '~')) or any(part in ('', '.', '..') for part in parts):
        raise DeclarationError(f'{source} declares path="{raw}", which is not a literal project-root-relative path')
    try:
        base, target = Path(root).resolve(), Path(root).joinpath(*parts)
        linked = any(link.is_symlink() or _is_junction(link)
                     for link in (Path(root).joinpath(*parts[:end]) for end in range(1, len(parts) + 1)))
        resolved = target.resolve()
        exists, regular = target.exists(), target.is_file()
    except (OSError, RuntimeError, ValueError) as error:
        raise DeclarationError(f'{source} declares path="{raw}", which cannot be checked ({type(error).__name__})')
    if linked or (resolved != base and base not in resolved.parents):
        raise DeclarationError(f'{source} declares path="{raw}", which is a link or leaves the project root')
    if not exists:
        raise DeclarationError(f'{source} declares path="{raw}", but that declared file does not exist; correct '
                               'the declaration')
    if not regular:
        raise DeclarationError(f'{source} declares path="{raw}", which is not a regular file; correct the declaration')
    return raw


def declared_reads(root: str) -> dict[str, list[Any]]:
    """{phase skill: [Declaration]}: the union of the root AGENTS.md and CLAUDE.md declarations, one per path and
    phase. Absent files declare nothing. Raises DeclarationError for an unreadable existing file or a malformed
    declaration."""
    out: dict[str, list[Any]] = {}
    for name in ROOT_RULES if root else ():
        file = Path(root) / name
        if not os.path.lexists(file):
            continue
        try:
            text = outside_fences(file.read_text(encoding='utf-8-sig', errors='replace'))
        except OSError as error:
            raise DeclarationError(f'{name} exists at the project root but cannot be read ({type(error).__name__})')
        try:
            parser = required_reads_module()
        except Exception as error:  # the plugin copy lacks its parser: fail closed at this boundary, never open
            sys.modules.pop('workflow_axa_required_reads', None)
            raise DeclarationError('the plugin\'s skills/rule-maker/scripts/required_reads.py cannot be loaded '
                                   f'({type(error).__name__}); reinstall one complete plugin version')
        for declaration in parser.parse(text):
            if declaration.error:
                raise DeclarationError(f'{name} has a {declaration.error}')
            declared_path(declaration.path, root, name)
            for phase in declaration.phases:
                listed = out.setdefault(DECLARED_PHASES[phase], [])
                same = next((d for d in listed if d.path == declaration.path), None)
                if same is None:
                    listed.append(declaration)
                elif same.paths and declaration.paths:  # two scoped declarations of one file: either scope applies
                    listed[listed.index(same)] = type(same)(same.line, same.text, same.phases, same.path,
                                                            same.paths + declaration.paths)
                elif same.paths:  # an unscoped declaration of the same file applies to every task
                    listed[listed.index(same)] = declaration
    return out


# The task's declared scope: its PLAN.md checkpoint line `- Scope paths:` (or `- Changed files:`), backticked
# root-relative files or folders (a folder ends with `/`). Prose elsewhere in the records is never scope.
SCOPE_LINE = re.compile(r'^\s*[-*]\s*(?:Scope paths|Changed files)\s*:(.*)$', re.I | re.M)

SCOPE_PATH = re.compile(r'`([^`\s]+)`')


def task_scope(transcript: str, cwd: str, root: str) -> list[str] | None:
    """The scope paths of the task that was current at the user's last message, or None (unknown) when there is no
    such task, it declares no scope line, or a scope entry is not a root-relative path. A record written for another
    task after that message never changes whose scope counts (N4)."""
    try:
        state = scan(Path(transcript), cwd)
    except (OSError, ValueError):
        return None
    tasks = state.get('tasks') or []
    then = next((name for name, at in reversed(tasks) if at <= state.get('last_user', -1)), None)
    if then is None:
        names = {name for name, _at in tasks}
        then = tasks[-1][0] if len(names) == 1 else None
    if then is None:
        return None
    try:
        text = checkpoint((Path(root) / 'docs' / 'plans' / then / 'PLAN.md').read_text(encoding='utf-8', errors='replace'))
    except OSError:
        return None
    found = []
    for value in SCOPE_LINE.findall(text):
        for item in value.strip().rstrip('.').split(','):
            item = item.strip()
            whole = SCOPE_PATH.fullmatch(item)
            if not whole or not required_reads_module().glob_ok(whole[1].rstrip('/').removeprefix('./')):
                return None  # one entry it can't read (unquoted, spaces, outside the root): the scope is unknown
            found.append(whole[1].removeprefix('./'))
    return found or None


def read_identity(path: str) -> str:
    """Exact normalized absolute path; Windows drive paths compare without case."""
    full = absolute(path, '').rstrip('/')
    return full.lower() if re.match(r'^[A-Za-z]:', full) else full


def required_read_problem(event: dict[str, Any], reads: ReadEvidence | None = None) -> str | None:
    """Why an incoming phase Skill call or report operation must wait for declared reads, or None."""
    tool, data = event.get('tool_name'), event.get('tool_input') or {}
    incoming = str(data.get('skill', '')).lstrip('/').split(':')[-1] if tool == 'Skill' else ''
    phase = incoming if incoming in DECLARED_PHASES.values() else ''
    report = tool in SHELLS and report_operation(str(data.get('command', '')), tool == 'PowerShell')
    transcript = str(event.get('transcript_path') or '')
    if not (phase or report) or not transcript:
        return None  # not a supported boundary, or no transcript: enforcement unavailable (SETUP.md)
    reads = reads or ReadEvidence(transcript)
    root = Project(str(event.get('cwd') or '')).root
    recovery = ('Reading files, skills and rules and the record.py task-record helper stay available; do not edit '
                'or disable the hook to pass this check.')
    try:
        declared = declared_reads(root)
    except DeclarationError as error:
        if report:  # only a report operation while a declared phase could be loaded is affected
            try:
                if not set(DECLARED_PHASES.values()) & reads.get()['loaded']:
                    return None
            except (OSError, ValueError):
                pass
            except EvidenceUnavailable:
                return (f'workflow-axa: the read-evidence library (hooks/read_evidence.py) is missing or broken, so '
                        f'the project\'s required reads cannot be checked. Repair the package. {recovery}')
        what = phase or 'this report operation'
        return (f'workflow-axa: {what} cannot check the project\'s required reads: {error}. Fix the declaration in '
                f'the project root ({root}), then retry. {recovery}')
    if not declared:
        return None  # an undeclared project keeps its existing behavior
    try:
        evidence = reads.get()
    except EvidenceUnavailable:  # T20: fail closed (it skipped the check while this lived in plain_reply.py)
        return (f'workflow-axa: the read-evidence library (hooks/read_evidence.py) is missing or broken, so the files '
                f'this project declares as required reads cannot be checked. Repair the package. {recovery}')
    except (OSError, ValueError):
        return (f'workflow-axa: the session transcript ({transcript}) cannot be read, so the files this project '
                f'declares as required reads cannot be checked before {phase or "this report operation"}. Restore '
                f'transcript access, then retry. {recovery}')
    wanted = [phase] if phase else [name for name in DECLARED_PHASES.values() if name in evidence['loaded']]
    applicable = [d for name in wanted for d in declared.get(name, ())]
    if any(d.paths for d in applicable):  # N3: a scoped read applies only to a task whose scope matches it
        scope = task_scope(transcript, str(event.get('cwd') or ''), root)
        applicable = [d for d in applicable if required_reads_module().applies(d, scope)]
    opened = {read_identity(path) for path in evidence['complete'] if is_absolute(path) or path.startswith('~')}
    missing = list(dict.fromkeys(d.path for d in applicable
                                 if read_identity(root.rstrip('/') + '/' + d.path) not in opened))
    if not missing:
        return None
    before = phase or f'this report operation while {", ".join(n for n in wanted if declared.get(n))} is loaded'
    return (f'workflow-axa: this project\'s root AGENTS.md/CLAUDE.md requires a complete read in the current context '
            f'before {before}. Not yet read: {", ".join(missing)} (relative to {root}). Read each file whole with the '
            'Read tool by that path (no offset or limit), then retry. A failed, partial, truncated, subagent or '
            f'pre-compaction read does not count. {recovery}')


def unplaced_refusal(reason: str) -> str:
    """T1: a write the checker can't place is refused in a workflow session, with the ways on."""
    return (f"workflow-axa: can't place this write: {reason}. Write each destination as an explicit path in a plain "
            "command (such as `rm <file>`) or use the Edit or Write tool, and retry; or list `run: <the exact command>` "
            "among the operations of an approved offer.")


def holder_problem(targets: list[tuple[str, str, str]], project: Project) -> str | None:
    """Deleting or moving a folder that holds the project takes the project along (T1)."""
    for kind, where, label in targets:
        if kind == 'path' and (DELETING in label or MOVING in label) and not project.contains(where) \
                and project.reaches(where):
            return (f'workflow-axa: {label} deletes or moves a folder that holds this project ({project.root}). '
                    'Name the files inside the project instead.')
    return None


INSTALL = re.compile(r'(?:^|[;&|(]\s*)(?:npm\s+(?:i|install|ci|add)\b|yarn\s+(?:add|install|dlx)\b'
                     r'|pnpm\s+(?:add|install|i|dlx)\b|composer\s+(?:install|require|update)\b'
                     r'|(?:pip3?|(?:python3?|py)(?:\s+-3[\d.]*)?\s+-m\s+pip|uv\s+pip)\s+install\b)', re.I | re.M)

NPX = re.compile(r'(?:^|[;&|(]\s*)(?:npx|bunx|npm\s+exec)\s+(?:-{1,2}[\w-]*\s+)*([@\w./-]+)', re.I | re.M)

INSTALL_WORD = re.compile(r'\b(?:install\w*|npm ci|npx|bunx|dlx|npm exec|(?:p?npm|yarn) (?:add|i)|composer require)\b')
DIRECT_INSTALL = re.compile(
    r"^(?:(?:yes|ok|okay|please|sure|approved)[, ]+)*(?:you (?:may|can) |go ahead (?:with (?:the )?|and ))?"
    r"(?:install(?:s)?\b|installing is (?:fine|ok|allowed)\b|run (?:npm ci|npx|bunx|npm exec)\b)")

INSTALL_REFUSAL = re.compile(r"(?<!\w)(?:no|not|don'?t|never|niet|nee|geen|stop|cancel|avoid|skip|revoke[ds]?|"
                             r"withdraw[ns]?|retract(?:ed|s)?)(?!\w)")


def withdraws_install(words: str) -> bool:
    return any(INSTALL_REFUSAL.search(clause) and (INSTALL_WORD.search(clause) or "dependencies" in clause)
               for clause in CLAUSE.split(words))

CLAUSE = re.compile(r'[.!?;,]+(?:\s|$)|\s+but\s+')


def bin_name(spec: str) -> str:
    """The command an npx-style package spec runs: `@scope/pkg@1.2` runs `pkg`, `vitest@latest` runs `vitest`."""
    spec = re.sub(r'(?<=.)@[^/@]*$', '', spec)
    return spec.rsplit('/', 1)[-1] or spec


def allows_install(words: str) -> bool:
    """The user's latest words allow installing: a clause (split at sentence punctuation, commas and "but") that
    names installing and has no refusal word. "install it, no need to ask" allows; "do not install" does not."""
    if len(words) >= 4000 or re.search(r"\b(?:failed|fails|error|errors|succeeded|completed|worked|broken|done)\b", words):
        return False
    return bool(DIRECT_INSTALL.match(words)) and not withdraws_install(words)


_INSTALL_FLAGS = frozenset(("--ignore-scripts", "--no-audit", "--no-fund", "--save-dev", "-D", "--save-exact",
                            "--frozen-lockfile", "--immutable", "--no-interaction", "--no-scripts", "--no-plugins",
                            "--no-dev", "--dev", "--prefer-dist", "--legacy-peer-deps"))
_PACKAGE = re.compile(r"(?:@[a-z0-9][a-z0-9_.-]*/)?[a-z0-9][a-z0-9_.-]*(?:@[a-zA-Z0-9][a-zA-Z0-9_.-]*)?")
_COMPOSER_PACKAGE = re.compile(r"[a-z0-9][a-z0-9_.-]*/[a-z0-9][a-z0-9_.-]*(?::[a-zA-Z0-9][a-zA-Z0-9_.-]*)?")
_INSTALL_VERBS = {"npm": ("ci", "install", "add", "i"), "pnpm": ("install", "add", "i"),
                  "yarn": ("install", "add"), "composer": ("install", "require")}


def install_operation(root: Path, command: str) -> str:
    """A repeatable offer operation for one root-level command and one set of dependency inputs."""
    parts = command.split(" ")
    if len(parts) < 2 or parts[1] not in _INSTALL_VERBS.get(parts[0], ()):
        raise ValueError("use a plain npm, pnpm, yarn or composer install command")
    manager, verb, *args = parts
    composer = manager == "composer"
    package = _COMPOSER_PACKAGE if composer else _PACKAGE
    packages = [arg for arg in args if arg not in _INSTALL_FLAGS]
    if not all(package.fullmatch(arg) for arg in packages) or (
            packages and (verb == "ci" or (manager != "npm" and verb == "install"))):
        raise ValueError("only simple registry package names and local install flags are supported")
    if not root.is_absolute() or Project(str(root)).root != absolute(str(root), ""):
        raise ValueError("use the project root")
    manifest = "composer.json" if composer else "package.json"
    locks = {"composer": ("composer.lock",), "npm": ("package-lock.json", "npm-shrinkwrap.json"),
             "pnpm": ("pnpm-lock.yaml",), "yarn": ("yarn.lock",)}[manager]
    configs = () if composer else (".npmrc", ".yarnrc", ".yarnrc.yml", "pnpm-workspace.yaml")
    digest = hashlib.sha256(root.resolve().as_posix().encode("utf-8"))
    present = set()
    for name in (manifest, *locks, *configs, "AGENTS.md", "CLAUDE.md", "AGENTS.override.md", "CLAUDE.local.md"):
        path = root / name
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(mode) or path.resolve() != root.resolve() / name:
            raise ValueError(f"{name} must be a regular project file")
        data = path.read_bytes()
        if name == manifest:
            config = json.loads(data)
            if not isinstance(config, dict) or "workspaces" in config:
                raise ValueError("use direct permission for workspace installs")
        if name == "pnpm-workspace.yaml":
            raise ValueError("use direct permission for workspace installs")
        present.add(name)
        digest.update(name.encode("ascii") + b"\0" + hashlib.sha256(data).digest())
    if manifest not in present:
        raise ValueError(f"missing {manifest}")
    locked = verb == "ci" or (composer and verb == "install") or "--immutable" in args or "--frozen-lockfile" in args
    if locked and present.isdisjoint(locks):
        raise ValueError("a locked restore requires its lockfile")
    return f"install: {command} [sha256:{digest.hexdigest()}]"


def install_problem(event: dict[str, Any]) -> str | None:
    """Loop w7 (Altinstar): `npx vitest` without node_modules downloaded vitest from the registry. In a session the
    phase gate is active for, check direct permission first. The offer hook also checks scoped install grants. The
    words come from the same extraction as consent: real user messages, AskUserQuestion answers and slash-command
    arguments; never tool output, task notifications or system notes."""
    if event.get('tool_name') not in SHELLS or not event.get('transcript_path'):
        return None
    command = str((event.get('tool_input') or {}).get('command', ''))
    found = INSTALL.search(command)
    if not found:
        tool = NPX.search(command)
        if not tool:
            return None
        cwd = Path(str(event.get('cwd') or '.'))
        name = bin_name(tool.group(1))
        targets = [cwd] + [cwd / t for t in re.findall(r'\bcd\s+["\']?([^"\'\s;&|]+)', command)]
        for folder in targets:
            for parent in [folder, *folder.parents]:
                if any((parent / 'node_modules' / '.bin' / (name + ext)).exists() for ext in ('', '.cmd')):
                    return None
        what = f'`{tool.group(0).strip(" ;&|(")}` ({name} is not installed in this project, so it would be downloaded)'
    else:
        what = f'`{found.group(0).strip(" ;&|(")}`'
    try:
        state = scan(Path(str(event['transcript_path'])), Project(str(event.get('cwd') or '')).cwd)
    except (OSError, ValueError):
        return None  # judge() handles an unreadable transcript for the writes it gates
    if not state['active'] or (not state.get('install_question') and allows_install(state['last_words'])):
        return None
    return (f"workflow-axa: {what} installs packages or contacts a package registry. Never install on your own: ask "
            "the owner with the plan, or use what the project or main checkout already has (TASK-FOLDER: a fresh "
            "worktree has no installed dependencies).")


STYLE_CUES = ('inline-or-runtime-style', 'style-injection-or-css-in-js')


def ui_cues() -> dict[str, re.Pattern[str]]:
    """The review cues of ui-design's review_ui_diff.py, loaded from this package; none when it is missing."""
    script = PACKAGE / 'skills' / 'ui-design' / 'scripts' / 'review_ui_diff.py'
    try:
        spec = importlib.util.spec_from_file_location('workflow_axa_review_ui_diff', script)
        if spec is None or spec.loader is None:
            raise ImportError('No loader for the workflow helper')
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module  # its dataclasses look their module up while it loads
        try:
            spec.loader.exec_module(module)
        finally:
            sys.modules.pop(spec.name, None)
        return dict(module.COMPILED)
    except (OSError, ImportError, AttributeError, SyntaxError):
        return {}


def edit_texts(event: dict[str, Any], path: str) -> tuple[str, str]:
    """The text an edit replaces and the text it writes (for Write: the committed file and the new content)."""
    data = event.get('tool_input') or {}
    pairs = []
    if event.get('tool_name') == 'Edit':
        pairs = [(str(data.get('old_string') or ''), str(data.get('new_string') or ''))]
    elif event.get('tool_name') == 'MultiEdit':
        pairs = [(str(e.get('old_string') or ''), str(e.get('new_string') or ''))
                 for e in data.get('edits') or [] if isinstance(e, dict)]
    elif event.get('tool_name') == 'Write':
        old = ''
        root = worktree(path)
        if root:
            try:
                done = subprocess.run(['git', '-C', root, 'show', f'HEAD:{relative(path, root)}'], capture_output=True,
                                      text=True, encoding='utf-8', errors='replace', timeout=2)
                old = done.stdout if done.returncode == 0 else ''
            except (OSError, subprocess.SubprocessError):
                old = ''
        pairs = [(old, str(data.get('content') or ''))]
    return '\n'.join(o for o, _ in pairs), '\n'.join(n for _, n in pairs)
