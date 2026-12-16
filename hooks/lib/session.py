"""The session state the legacy checker and approval.py read from a transcript (`scan`): whether the workflow is
active, the current task, the owner's latest words, and the plan presentations of the legacy route.

Moved from phase_gate.py (audit 2026-12, A6) so approval.py no longer loads phase_gate.py; `feed` is unchanged.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote, urlsplit

from .types import ScanState
from .paths import Project, absolute, is_absolute, key, slash, worktree
from .shell import EDIT_TOOLS, OFFER_LABEL, SHELLS, shell_writes
from .state import digest, source_version
from .transcript import (PHASES, SKILL_READ, TASK_NAMED, TASK_PATH, TYPED, _HOLD, _LIMIT, cached_lines, clean,
                         control_intent, queued_text, user_text)
from . import state as _state


# An offer is a line of the same form, optionally a list item, quoted or in bold: `**Small change:** a.ts — x`.
# V2: a line wholly wrapped in one inline-code span loses one leading and the matching trailing backtick.
SMALL_OFFER_LINE = re.compile(r'^[ \t>*_-]*(`)?[ \t>*_-]*Small change:[*_]*[ \t]*(.*?)(?(1)`)[ \t\r]*$', re.M | re.I)

# Uppercase R identifiers belong to requirements unless explicitly introduced as a revision.
# Keep lowercase rN checkpoint notation and numbered plan/review filenames; exclude qualified IDs.
REVISION = re.compile(r'\b(?i:revision)\s+[rR]?(\d+)(?![\w-])|'
                      r'(?:(?<![\w/-])r|\b(?:plan|review)-r)(\d+)(?![\w-])')


def valid_state(state: Any) -> bool:
    """A scan cache entry has every field of fresh_state(), each of the same type (feed() may add optional ones)."""
    fresh = fresh_state()
    return isinstance(state, dict) and set(fresh) <= set(state) and all(
        isinstance(state[k], type(v)) and not (isinstance(state[k], bool) != isinstance(v, bool))
        for k, v in fresh.items()) and all(isinstance(t, list) and len(t) == 2 and isinstance(t[0], str)
                                          and isinstance(t[1], int) for t in state['tasks'])


TASK_REVIEW = re.compile(r'docs/plans/([A-Za-z0-9][\w.-]*?)/(?:reviews/)?([\w.-]+\.html)\b')

BARE_REVIEW = re.compile(r'(?<![\w/.-])reviews/([\w.-]+\.html)\b')

REPORT_REFERENCE = re.compile(r'(?:(?:[A-Za-z]:/|/)[^\n`<>"\']*?)?'
                              r'docs/plans/[A-Za-z0-9][\w.-]*?/(?:reviews/)?[\w.-]+\.html'
                              r'(?=[*_]*(?:$|[\s`<>"\'\]),;]|\.(?=\s|$)|[!?](?=\s|$)))')

INLINE_TARGET = re.compile(r'''\s*(?:<([^<>"'\r\n]+)>|([^\s<>"']+))(?:\s+(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\((?:[^()\\]|\\.)*\)))?\s*''')

URI_REFERENCE = re.compile(r'(?<![\w+.-])(?:[A-Za-z][\w+.-]*://|[A-Za-z][\w+.-]+:)'
                           r'[^\s`<>"\'()]+')

# Report fingerprints this hook leaves in the transcript as host-recorded hook context (never agent text): one after a
# tool call that names a task report (read, written or rendered), and one when the owner answers.
SHOWN_MARK, REPLY_MARK = 'workflow-axa report fingerprint', 'workflow-axa report at owner reply'

FINGERPRINT = re.compile(r'^(workflow-axa report (?:fingerprint|at owner reply)): (docs/plans/\S+?\.html) sha256=([0-9a-f]{64})$', re.M)


def fresh_state() -> dict[str, Any]:
    return {'v': source_version(), 'offset': 0, 'head': '', 'mark': '', 'n': 0, 'lines': 0, 'parsed': 0,
            'active': False, 'rules': False, 'tasks': [], 'users': [], 'presented': {}, 'asks': {}, 'last_user': -1,
            'last_words': '', 'report_presented': {}, 'chat_presented': {}, 'paused_tasks': {},
            'shown_at': {}, 'shown_roots': {}, 'chat_roots': {}, 'user_tasks': {}, 'fingerprints': {}, 'replies': {}, 'task_roots': {},
            'small_shown': {}}


def set_task(state: dict[str, Any], name: str, n: int, record: str = '', written: bool = False) -> None:
    """Make `name` the current task. A record the agent writes (`written`) for a task the owner paused is a handoff note:
    it does not make that task current again (Putten, 2026-11-07). The owner naming the task still does."""
    current = state['tasks'][-1][0] if state['tasks'] else None
    if written and name != current and name in state.get('paused_tasks', {}):
        return
    if name and not re.search(r'\.\w{1,4}$', name) and (not state['tasks'] or state['tasks'][-1][0] != name):
        state['tasks'].append([name, n])
    root = worktree(record) if name and record else None
    if root:  # where this task's records were written: a task spanning several repositories keeps one record set
        state.setdefault('task_roots', {})[name] = slash(root)


def add_words(state: dict[str, Any], n: int, text: str, kind: str) -> None:
    """Retain the full answer, including restrictions; oversized answers cannot be clipped into consent."""
    raw = re.sub(r'\s*\(recommended\)\s*$', '', text, flags=re.I)
    words = clean(raw)
    state['users'].append([n, words[:16000], len(words) > 16000, kind])
    state['install_question'] = '?' in raw or (state['last_user'] == n and state.get('install_question', False))
    state['last_words'] = (state['last_words'] + ' . ' if state['last_user'] == n else '') + words[:4000]
    state['last_user'] = n
    task = state['tasks'][-1][0] if state['tasks'] else '*'
    state['user_tasks'][str(n)] = task
    intent = control_intent(raw)
    # One message can arrive in several parts (several answers). It resumes only when no part holds
    # the build back: a pause or a hold word in any part keeps or restores the pause.
    if intent is None and ('?' in raw or (_HOLD.search(words) and not _LIMIT.match(words))):
        intent = 'held'
    intents = state.setdefault('intents', {})
    rank: dict[str | None, int] = {'pause': 3, 'held': 2, 'resume': 1}
    if rank.get(intent, 0) > rank.get(intents.get(str(n), ''), 0) or str(n) not in intents:
        intents[str(n)] = intent
    lifted = state.setdefault('lifted', {})
    if intents[str(n)] in ('pause', 'held') and str(n) in lifted:
        for key, at in lifted.pop(str(n)).items():
            state['paused_tasks'][key] = at
    if intent == 'pause':
        state['paused_tasks'][task] = n
    elif intents[str(n)] == 'resume':
        before = {key: state['paused_tasks'].pop(key) for key in (task, '*') if key in state['paused_tasks']}
        if before:
            lifted.setdefault(str(n), {}).update(before)


def local_report_target(reference: str) -> str:
    """Resolve absolute local file URIs; remote/unknown schemes are not local report paths."""
    reference = reference.strip()
    if not URI_REFERENCE.match(reference):
        path = slash(reference).removeprefix('./').split('#', 1)[0]
        if not (is_absolute(path) or path.startswith('docs/plans/')) or '?' in path:
            return ''
    else:
        try:
            uri = urlsplit(reference)
            if uri.scheme.lower() != 'file' or uri.netloc.lower() not in ('', 'localhost') or uri.query:
                return ''
            path = slash(unquote(uri.path, errors='strict'))
        except (ValueError, UnicodeError):
            return ''
        if not path.startswith('/') or path.startswith('//'):
            return ''
        if re.match(r'^/[A-Za-z]:/', path):
            path = path[1:]  # file:///C:/... is a Windows drive path, not POSIX /C:/...
    found = TASK_REVIEW.search(path)
    if not found or found.end() != len(path) or re.search(r'[\x00-\x1f`<>"\']', path):
        return ''
    return path


def inline_link_end(text: str, start: int) -> int | None:
    """Find the end of one whole link payload, treating titles and angle targets as opaque."""
    i, depth, quote, angle = start, 1, '', False
    while i < len(text) and depth:
        char = text[i]
        if char == '\\' and i + 1 < len(text):
            i += 2
            continue
        if quote:
            if char == quote:
                quote = ''
        elif angle:
            if char == '>':
                angle = False
        elif char in ('"', "'"):
            quote = char
        elif char == '<':
            angle = True
        elif char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
        i += 1
    return i if not depth else None


def presentation_references(text: str) -> list[str]:
    """Read paths/URIs atomically; consume balanced labels and opaque destinations without rewriting either."""
    references, normalized, i = [], slash(text), 0
    while i < len(text):
        uri = URI_REFERENCE.match(text, i)
        if uri:
            target = local_report_target(uri.group(0))
            if target:
                references.append(target)
            i = uri.end()
            continue
        if text[i] == '[':
            start, depth = i, 1
            i += 1
            while i < len(text) and depth:
                if text[i] == '\\' and i + 1 < len(text) and text[i + 1] in '\\[]':
                    i += 2
                    continue
                depth += (text[i] == '[') - (text[i] == ']')
                i += 1
            if depth:
                break
            after = i
            while after < len(text) and text[after].isspace():
                after += 1
            if after < len(text) and text[after] == ':':
                return []  # unsupported reference definitions: never infer their target from a label
            if after < len(text) and text[after] == '(':
                end = inline_link_end(text, after + 1)
                if end is None:
                    break  # no malformed suffix can leak into bare path parsing
                link_match = INLINE_TARGET.fullmatch(text[after + 1:end - 1])
                if link_match and not (start and text[start - 1] == '!'):
                    path = local_report_target(link_match.group(1) or link_match.group(2))
                    if path:
                        references.append(path)
                i = end
            continue
        reference = REPORT_REFERENCE.match(normalized, i)
        if reference:
            references.append(reference.group(0))
            i = reference.end()
        else:
            i += 1
    return references


def present_reports(state: dict[str, Any], text: str, n: int, cwd: str) -> None:
    """Bind visible report references to the workspace actually named, not the edited target's copy."""
    for reference in presentation_references(text):
        found = TASK_REVIEW.search(reference)
        if found is None:
            continue
        task, report = found.groups()
        prefix = reference[:found.start()]
        root = absolute(prefix, cwd) if prefix else Project(cwd).root
        reports = state['report_presented'].setdefault(task, {})
        reports.setdefault(report.lower(), n)
        state['presented'][task] = max(reports.values())
        shown = state['shown_at'].setdefault(task, {})
        shown[report.lower()] = (shown.get(report.lower(), []) + [n])[-50:]
        roots = state['shown_roots'].setdefault(task, {})
        roots[report.lower()] = (roots.get(report.lower(), []) + [[n, root]])[-50:]
    # Kit run 8: the plan was named as `reviews/plan-r2.html`, relative to the current task's folder. A bare name
    # counts for the current task only when that report exists in its folder.
    current = state['tasks'][-1][0] if state['tasks'] else None
    if not current:
        return
    home = state.get('task_roots', {}).get(current) or Project(cwd).root
    for name in BARE_REVIEW.findall(slash(text)):
        if home and (Path(home) / 'docs' / 'plans' / current / 'reviews' / name).is_file():
            reports = state['report_presented'].setdefault(current, {})
            reports.setdefault(name.lower(), n)
            state['presented'][current] = max(reports.values())
            shown = state['shown_at'].setdefault(current, {})
            shown[name.lower()] = (shown.get(name.lower(), []) + [n])[-50:]
            roots = state['shown_roots'].setdefault(current, {})
            roots[name.lower()] = (roots.get(name.lower(), []) + [[n, slash(home)]])[-50:]


def small_offers(state: dict[str, Any], text: str, n: int, task: str | None, origin: str = '') -> None:
    """H4: record each `Small change: <files> — <what changes>` line of a delivered assistant message or
    AskUserQuestion question as an offer of exactly that file set, under the task current when it was shown, with the
    project root it was shown in (T7: an earlier session's offer is bound to its workspace). An offer while no task is
    current counts for none; other path words in the message never count."""
    if not task:
        return
    root = key(Project(origin).root) if origin else ''
    for found in SMALL_OFFER_LINE.finditer(text):
        files = sorted({key(f) for f in small_files(found.group(2))})
        if files:
            rows = state.setdefault('small_shown', {}).setdefault(task, [])
            rows.append([n, files, small_description(found.group(2), offer=True), root])
            del rows[:-20]


def owner_said(state: dict[str, Any], n: int, text: str) -> None:
    """A real user message, typed at the prompt or while the agent was working."""
    for a, b in TASK_NAMED.findall(slash(text)):
        set_task(state, a or b, n)
    if '<command-name>' in text:
        state['last_user'] = n  # a slash command: its arguments are not consent
        args = re.search(r'<command-args>(.*?)</command-args>', text, re.S)
        state['last_words'] = clean(args.group(1))[:4000] if args else ''
        state['install_question'] = bool(args and '?' in args.group(1))
    else:
        add_words(state, n, text, 'msg')


def feed(state: dict[str, Any], entry: dict[str, Any], raw: str, cwd: str) -> None:
    """Fold one transcript entry into the state."""
    n = state['n']
    state['n'] += 1
    content = (entry.get('message') or {}).get('content')
    if entry.get('type') == 'attachment':  # recorded by the host from this hook's own output, not by the agent
        hook = entry.get('attachment') or {}
        text = queued_text(entry)
        if text is not None:
            state['active'] = state['active'] or bool(TYPED.search(text))
            owner_said(state, n, text)
            return
        if hook.get('type') == 'hook_additional_context' and hook.get('hookEvent') in ('PostToolUse', 'UserPromptSubmit') \
                and not entry.get('isSidechain'):
            for mark, path, sha in FINGERPRINT.findall('\n'.join(str(line) for line in hook.get('content') or [])):
                found = TASK_REVIEW.fullmatch(path) or TASK_REVIEW.match(path)
                if not found:
                    continue
                rows = state['replies' if mark == REPLY_MARK else 'fingerprints'].setdefault(found.group(1), {})
                seen = rows.setdefault(found.group(2).lower(), [])
                if mark == REPLY_MARK:
                    # report_check reads only the first mark after an owner message. Hand-backs and notifications
                    # also fire UserPromptSubmit; their marks are dropped rather than allowed to push the answer's
                    # own mark out of a capped list. At most one mark per owner message, so no cap is needed.
                    if not seen or seen[-1][0] < state['last_user']:
                        seen.append([n, sha])
                elif not seen or seen[-1][1] != sha:  # a repeat of the latest hash adds nothing to report_check
                    rows[found.group(2).lower()] = (seen + [[n, sha]])[-50:]
        return
    if entry.get('type') == 'user':
        typed = content if isinstance(content, str) else '\n'.join(
            str(b.get('text', '')) for b in content or [] if isinstance(b, dict) and b.get('type') == 'text')
        typed = re.sub(r'<system-reminder>.*?</system-reminder>', ' ', typed, flags=re.S)
        state['active'] = state['active'] or (not entry.get('isMeta') and bool(TYPED.search(typed)))
        text = user_text(entry)
        if text is not None:
            owner_said(state, n, text)
            return
        result = entry.get('toolUseResult')
        if not entry.get('isSidechain') and not entry.get('isMeta') \
                and isinstance(result, dict) and isinstance(result.get('answers'), dict) and isinstance(content, list):
            for block in content:
                if not isinstance(block, dict) or block.get('type') != 'tool_result' or block.get('is_error'):
                    continue
                asked = state['asks'].pop(block.get('tool_use_id'), None)
                if asked is None:
                    continue
                at, origin, questions, *asked_task = asked
                for question, value in result['answers'].items():
                    if question in questions:
                        # A matched host answer establishes that this question was actually delivered.
                        # The question alone, a cancelled tool or thinking never presents/approves anything.
                        present_reports(state, question, at, origin)
                        small_offers(state, question, at, asked_task[0] if asked_task else None, origin)
                        add_words(state, n, str(value), 'answer')
        return
    if entry.get('type') != 'assistant' or entry.get('isSidechain') or not isinstance(content, list):
        return
    # Only user-visible assistant text presents a plan. Writing its file or loading a
    # phase is not presentation. Repeating a link to the same immutable report is harmless.
    visible = '\n'.join(str(b.get('text', '')) for b in content
                        if isinstance(b, dict) and b.get('type') == 'text')
    origin = str(entry.get('cwd') or cwd)
    present_reports(state, visible, n, origin)
    small_offers(state, visible, n, state['tasks'][-1][0] if state['tasks'] else None, origin)
    if re.search(r'\b(?:plan|proposal|implementation scope)\b', visible, re.I):
        # T7 (P3): a presentation that names no revision is kept under '*'; it counts only for a task whose checkpoint
        # names exactly one revision (approval_problem decides).
        named = [str(int(a or b)) for a, b in REVISION.findall(visible)] or ['*']
        for task in TASK_PATH.findall(slash(visible) + '/'):
            for revision in named:
                state['chat_presented'].setdefault(task, {}).setdefault(revision, n)
                roots = state['chat_roots'].setdefault(task, {})
                roots[revision] = (roots.get(revision, []) + [[n, key(Project(origin).root)]])[-50:]
    for block in content:
        if not isinstance(block, dict) or block.get('type') != 'tool_use':
            continue
        name, data = block.get('name'), block.get('input') or {}
        current = state['tasks'][-1][0] if state['tasks'] else None
        if name == 'AskUserQuestion' and block.get('id'):
            questions = [q['question'] for q in data.get('questions', [])
                         if isinstance(q, dict) and isinstance(q.get('question'), str)]
            state['asks'][block['id']] = [n, origin, questions, current]
            state['asks'] = dict(list(state['asks'].items())[-200:])
        elif name == 'Skill':
            skill = str(data.get('skill', '')).split(':')[-1]
            state['active'] = state['active'] or skill == 'workflow' or skill in PHASES
            state['rules'] = state['rules'] or skill == 'rule-maker'
        elif name == 'Read' and not data.get('limit') and not data.get('offset') \
                and SKILL_READ.search(slash(str(data.get('file_path', '')))):
            state['active'] = True  # the router's fallback: a whole read loads the skill
        elif name in EDIT_TOOLS:
            found = TASK_PATH.search(slash(str(data.get('file_path') or data.get('notebook_path') or '')) + '/')
            if found:
                set_task(state, found.group(1), n, slash(str(data.get('file_path') or data.get('notebook_path') or '')),
                         written=True)
        elif name in SHELLS:
            for kind, where, label in shell_writes(str(data.get('command', '')), str(entry.get('cwd') or cwd),
                                                   name == 'PowerShell'):
                for task in TASK_PATH.findall(where + '/') if kind == 'path' and not label.startswith(OFFER_LABEL) else []:
                    set_task(state, task, n, where, written=True)


def scan(path: Path, cwd: str) -> ScanState:
    """The transcript's state. Complete lines are folded in once and cached under the system temp folder (keyed by
    the transcript path, checked by the first and last 4 KB read: transcript.cached_lines), so each call parses only
    the new lines. Raises OSError or ValueError when the file cannot be read as a transcript."""
    cache = _state.CACHE_DIR / (digest((str(path.resolve()) + '\n' + key(absolute(cwd, '')) + '\n' + source_version())
                                       .encode('utf-8')) + '.json')

    def fold(chunk: bytes, into: dict[str, Any]) -> None:
        for line in chunk.split(b'\n'):
            if not line.strip():
                continue
            into['lines'] += 1
            if b'"tool_result"' in line and b'"answers"' not in line and b'"origin"' not in line:
                into['parsed'] += 1  # a tool's output: never consent, task or skill state
                into['n'] += 1
                continue
            text = line.decode('utf-8', errors='replace')
            try:
                entry = json.loads(text)
            except ValueError:
                continue
            if isinstance(entry, dict):
                into['parsed'] += 1
                feed(into, entry, text, cwd)

    state, tail = cached_lines(path, cache, source_version(), valid_state, fresh_state, fold)
    if tail:  # a last line without a newline yet: judge it, do not cache it
        state = json.loads(json.dumps(state))
        fold(tail, state)
    if state['lines'] and not state['parsed']:
        raise ValueError('no JSON lines')
    return cast(ScanState, state)


SMALL_DASH = re.compile(r'(?:^|\s+)(?:—|–|--|-)(?:\s+|$)')


def small_files(rest: str) -> list[str]:
    """The comma-separated file part of a Small change line (before ` — `), each without quotes, backticks or `./`."""
    listed = SMALL_DASH.split(rest.strip(), maxsplit=1)[0]
    names = [slash(n.strip().strip('`"\'').strip()).removeprefix('./') for n in listed.split(',')]
    return [n for n in names if n]


# RR1: a short question to the owner after the description ("Approve?", "OK?", "Shall I proceed?"). Only these words,
# so a question that adds to the change ("Also delete the Cancel button?") stays part of the description.
SMALL_ASK = re.compile(r'(?<=[.!?])\s+(?:(?:approve|approved|ok|okay|go|ahead|proceed|shall|should|can|may|i|we|it|this|'
                       r'that|yes|fine|good|sound|sounds|agree|agreed|confirm|do|you|apply)\b[\s,]*){1,5}\?$', re.I)


def small_description(rest: str, offer: bool = False) -> str:
    """SP8: the `<what changes>` part of a Small change line (after ` — `), whitespace-normalized. RR1: surrounding
    `*`/`_` emphasis and end punctuation are dropped, and on an offer a short approval question after it; the words
    themselves must still match exactly."""
    parts = SMALL_DASH.split(rest.strip(), maxsplit=1)
    text = ' '.join(parts[1].split()) if len(parts) > 1 else ''
    if offer:
        text = SMALL_ASK.sub('', text)
    previous = None
    while text != previous:
        previous = text
        text = text.strip().rstrip('.!?').strip()
        if len(text) > 1 and text[0] in '*_' and text[-1] == text[0]:
            text = text.strip(text[0])
    return text
