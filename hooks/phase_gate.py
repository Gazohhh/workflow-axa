"""The retained legacy checker (since the 2.9.0 cutover, T17/T19).

PreToolUse is hooks/approval.py. This file decides a write only for a task the owner listed as a pre-offer approval
(legacy_inventory.py), reached through approval.py's dispatch (run_legacy, as its own process), and keeps its
PostToolUse/UserPromptSubmit fingerprints for those tasks. Since 2.16 the helpers approval.py shares with it live in
hooks/lib/ (audit 2026-12, A1/A6) and are imported back here under their old names: shell and path parsing
(lib/shell.py, lib/paths.py), the kept safeguards and read checks (lib/checks.py), transcript reading
(lib/transcript.py, lib/session.py), the signed cache and log (lib/state.py). Change this file only for legacy tasks,
with the reason in the CHANGELOG; shared parsing belongs in hooks/lib/, new approval rules in approval.py. Where each
check lives: docs/RULE-CONTRACTS.md. It retires after at least two releases and diagnostics showing no active task
depends on a legacy approval (UPGRADE.md).

The original description, for the legacy route:

PreToolUse hook: after /workflow, code edits and git writes need the current task's recorded approval.

Hooqd retro (2026-11-03): after "Let's do that, push when done" the agent edited code and pushed with no task folder.
The audit of 2026-11-03 (task 2026-11-03-audit-hardening, E1-E8, D1) then found that any phase name in the transcript
counted as permission, chat text granted the lightweight route, and many shell writes slipped past. The rules now:

- The gate is active once the session typed or loaded the workflow router or a phase skill. Loading a phase grants
  nothing by itself.
- Each written target is judged on its own, with `..` resolved and after any `cd`. Free: task records and output
  (`docs/plans/**`, `.artifacts/**` of the target's worktree, and a fixture repository with its own `.git` inside the
  project's `.artifacts`), anything outside the project (the cwd's worktree and the other worktrees of the same
  repository), and rule files while rule-maker is loaded.
- Every other write, and every git write, needs the current task: the `docs/plans/<task>/` the session last wrote
  records in or the user named, looked up inside the target's git worktree. Its PLAN.md checkpoint must either list
  the file on a `- Lightweight edit: <files> — <why>` line (which also allows a `git commit` of only those files
  when the user's latest message asks to commit), or carry an `- Approval:` line that approves, waives or
  reconciles one legacy report (never "not approved", "proposed" or "pending") and quotes in double quotes words that
  match the complete real user answer after the named report was shown: this transcript, or a sibling `*.jsonl` in the same folder (an earlier
  session of the project, so a resumed task keeps its approval). A real user message is one the user typed (also
  while the agent was working), or the choice they picked in AskUserQuestion; tool output, meta entries,
  subagent prompts and hand-backs never count.
- Git commands that write files (`git apply <patch>`, `git checkout ... -- <files>`, `git restore <files>`) are also
  judged per file like an Edit; the files of `git apply` come from the patch headers, and a patch the gate cannot read
  is refused (H3, D36). A record of another approved task with its own write_paths does not stop a file write that
  only the earlier task's write_paths cover (H3, Q17).
- Small-change route (H4, R11): in a task with no plan report, a valid `- Small change: <files> — <what changes>` line
  (comma-separated, repository-relative, existing files; no folders or wildcards) allows writes to exactly those files
  once the Approval line quotes a whole real user message (or AskUserQuestion answer) that came after an offer: a
  `Small change: <files> — <what changes>` line (also wholly in inline code) in an assistant message or delivered question, shown while the task
  was current, with exactly the same file set. Other files, new files, deletions, moves, writes the gate cannot match
  to a file, and git writes outside the Lightweight-edit commit rule are refused with the full-route message. An
  invalid line counts as absent, and the refusal says why.
- A transcript that exists but cannot be read blocks the explicit edit tools. No transcript path: allowed.
- Install guard: in a session the gate is active for, package installs and npx-style downloads need the user's
  latest words (message, AskUserQuestion answer or slash-command arguments) to allow installing.

Shell commands are read best effort; command-text filtering is advice, not a security boundary (workflow/SETUP.md,
"What the hooks enforce"). Exits 0 on bad input.
"""
from __future__ import annotations

import json
import os
import sys

NOTE_TOOLS = ('Edit', 'Write', 'MultiEdit')
SHELL_QUOTING = str.maketrans('', '', '\\"\'`\r\n')


def silent_event(raw: str) -> bool:
    try:
        event = json.loads(raw)
    except ValueError:
        return True
    if not isinstance(event, dict):
        return True
    if event.get('hook_event_name') != 'PostToolUse' or event.get('tool_name') == 'AskUserQuestion':
        return False
    data = event.get('tool_input') or {}
    if not isinstance(data, dict):
        return True
    path = str(data.get('file_path')) if data.get('file_path') else ''
    if path and '.html' in '\n'.join((path, str(event.get('cwd') or ''), os.path.expanduser('~'))).lower():
        return False
    if event.get('tool_name') in ('Bash', 'PowerShell') \
            and '.html' in str(data.get('command') or '').translate(SHELL_QUOTING).lower():
        return False
    return not (event.get('tool_name') in NOTE_TOOLS and path and event.get('transcript_path')
                and not path.strip().lower().endswith(('.md', '.markdown')))


if __name__ == '__main__':
    HOOK_INPUT = sys.stdin.read()
    if silent_event(HOOK_INPUT):
        sys.exit(0)
    import io
    sys.stdin = io.StringIO(HOOK_INPUT)

import hashlib
import re
import time
from pathlib import Path

if os.path.dirname(os.path.abspath(__file__)) not in sys.path:  # -I leaves the script's folder off sys.path (lib/)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# The shared parsing library (audit 2026-12, A1): this file keeps the legacy checker; the names below are re-exported
# so the legacy code and its tests read them as before.
from typing import Literal  # noqa: E402
from lib.types import ScanState  # noqa: E402
from lib.paths import (RECORD, SPAR_RECORD, LOCAL_SHARE, Project, absolute, canonical, common_dir, is_absolute,  # noqa: E402,F401
                       key, local_hosts, plain_file, plain_unc, relative, slash, under, worktree)
from lib.state import (CACHE_DAYS, DEFAULT_CACHE_DIR, HOOK_SOURCES, LOG_LIMIT, axa_home, digest, hook_key,  # noqa: E402,F401
                       key_path, log_event, log_path, read_cache, seal, source_version, unseal, write_cache)
from lib.shell import *  # noqa: E402,F401,F403
from lib.shell import (DELETING, EDIT_TOOLS, GIT_FILE_WRITE, MCP_WRITE, MOVING, RECORD_TOOL, SHELLS,  # noqa: E402,F401
                       shell_report_paths, targets_of)
from lib.transcript import *  # noqa: E402,F401,F403
from lib.transcript import RESTRICTS, REVOKED, bare, clean, control_intent, _COURTESY, _ASK, _LIMIT, _HOLD  # noqa: E402,F401
from lib.session import *  # noqa: E402,F401,F403
from lib.session import REPLY_MARK, REVISION, SHOWN_MARK, TASK_REVIEW, scan, small_description, small_files  # noqa: E402,F401
from lib.checks import *  # noqa: E402,F401,F403
from lib.checks import (CLAUSE, INSTALL_REFUSAL, STYLE_CUES, EvidenceUnavailable, ReadEvidence, bulk_delete,  # noqa: E402,F401
                        checkpoint, edit_texts, holder_problem, install_problem, required_read_problem, ui_cues,
                        unplaced_refusal, unread_report_guides)

HOOK_PROTOCOL = '1'
RULE_FILE = re.compile(r'(?:^|/)(?:AGENTS|CLAUDE)(?:\.override|\.local)?\.md$|/\.claude/rules/', re.I)


# Approval line (TASK-FOLDER.md checkpoint): `- Approval (gate two): <approved/waived/legacy/not approved; ...>`.
APPROVAL = re.compile(r'^\s*[-*]\s*Approval\b[^:\n]*:(.*)$', re.M)
# A resumed task's later confirmation of the same revision: `- Reconfirmed (gate two): r1, <date>: "<words>"`.
RECONFIRMED = re.compile(r'^\s*[-*]\s*Reconfirmed\b[^:\n]*:(.*)$', re.M)
LIGHT_LINE = re.compile(r'^\s*[-*]\s*Lightweight edit:\s*(.+)$', re.M | re.I)
# H4 (R11, A15): `- Small change: <files> — <what changes>`, and the assistant message that offers it to the owner.
SMALL_LINE = re.compile(r'^\s*[-*]\s*Small change:[ \t]*(.*)$', re.M | re.I)
NEGATIVE = re.compile(r'\b(?:not|never|no)\s+(?:yet\s+)?(?:approved|waived|given)\b|\bunapproved\b|\bproposed\b'
                      r'|\bpending\b|\bawaiting\b|\brevoked\b|\bwithdrawn\b', re.I)
POSITIVE = re.compile(r'\b(?:approved|waived|legacy)\b', re.I)
# "no repor" (Putten, 2026-11-07) is a typo of "no report"; "no repository" is not.
NO_REPORT = re.compile(r'\b(?:no\s+(?:plan\s+|html\s+)?repo(?!sitor)\w*|without\s+(?:the\s+|an?\s+)?(?:html\s+|plan\s+)?report)\b', re.I)  # the user skipped the plan report
# T7 (P1, interim until the offer model): the owner's other ways of declining the report, in any message of the task.
# Each names the report or review.html itself, so "no code review needed" never waives it.
REPORT_WAIVER = re.compile(
    r"\b(?:no\s+need\s+(?:for|of)\s+(?:an?\s+|the\s+)?(?:html\s+|plan\s+)?report"
    r"|(?:don'?t|do\s+not)\s+need\s+(?:an?\s+|the\s+)?(?:html\s+|plan\s+)?report"
    r"|skip(?:ping)?\s+(?:the\s+)?(?:html\s+|plan\s+)?report"
    r"|(?:html\s+|plan\s+)?report\s+(?:is\s+)?not\s+needed"
    r"|(?:no|without|skip(?:ping)?)\s+(?:the\s+|a\s+)?review\.html"
    r"|review\.html\s+(?:is\s+)?not\s+needed)\b", re.I)


def report_waived(state: ScanState, task: str) -> bool:
    """A real owner message of this task declines the plan report (NO_REPORT or REPORT_WAIVER). Interim relief for
    P1/P2: the waiver and a later bare "Approve" combine. A report the owner later approves still counts as well. A
    message sent before any task was recorded counts only when this session has no other task (unambiguous)."""
    only = {name for name, _at in state.get('tasks', [])} <= {task}
    return any(state.get('user_tasks', {}).get(str(n), '*') in ((task, '*') if only else (task,))
               and (NO_REPORT.search(words) or REPORT_WAIVER.search(words))
               for n, words, _truncated, _kind in state.get('users', []))
QUOTE = re.compile(r'"([^"\n]+)"|\u201c([^\u201d\n]+)\u201d')


# Paths


# Shell commands


# The tool call


# The transcript


REFUSAL = re.compile(r"(?<!\w)(?:no|not|don'?t|niet|nee)(?!\w)")


AGREEMENT = re.compile(r'^\s*[-*]\s*Agreement\b[^:\n]*:(.*)$', re.M)
AGREED = re.compile(r'\b(?:agreed|waived|legacy|not required)\b', re.I)
NOT_AGREED = re.compile(r'\b(?:not|never|no)\s+(?:yet\s+)?agreed\b|\bpending\b|\bproposed\b|\bawaiting\b', re.I)


def agreement_problem(text: str) -> str | None:
    """Gate one on the two-gate route (T2 of 2026-11-12, owner Q7b a). Only checkpoints with an `Approval (gate two)`
    line are checked; older single-gate tasks and legacy approvals are not."""
    approval = next(iter(APPROVAL.findall(text)), None)
    if not re.search(r'^\s*[-*]\s*Approval\s*\(gate two\)', text, re.M | re.I) or (
            approval and re.search(r'\blegacy\b', QUOTE.sub('', approval), re.I)):
        return None
    return agreement_line_problem(text)


def agreement_line_problem(text: str) -> str | None:
    """The checkpoint's `- Agreement (gate one):` line read on its own: None when it is agreed, waived, legacy or not
    required, else why not. agreement_problem (legacy two-gate route) and `record.py offer create` (offers.py) both
    read it here."""
    found = AGREEMENT.search(text)
    if not found:
        return 'has no `- Agreement (gate one):` line'
    words = QUOTE.sub('', found.group(1))  # the owner's quoted words never decide the state
    agreed, negative = AGREED.search(words), NOT_AGREED.search(words)
    # The first state word decides: "agreed ..., awaiting approval" is agreed; "not agreed yet" is not.
    if not agreed or (negative and negative.start() <= agreed.start()):
        return f'records the agreement as "{found.group(1).strip()[:80]}", which is not agreed, waived, legacy or not required'
    return None


def lightweight_files(text: str, root: str) -> set[str]:
    files = set()
    for found in LIGHT_LINE.finditer(text):
        listed = re.split(r'\s+(?:—|–|--|-)\s+', found.group(1), maxsplit=1)[0]
        for name in re.split(r'[,\s]+', listed):
            name = slash(name.strip('`"\'')).removeprefix('./')
            if name:
                files.add(key(relative(absolute(name, root), root) if is_absolute(name) else name))
    return files


COMMIT_WORD = re.compile(r'\bcommit\b')


def owner_asks_commit(words: str) -> bool:
    """The owner's latest words ask for a commit: a clause (split like the install guard's) that says "commit" and has
    no refusal word. "just commit" asks; "do not commit" and "looks good" do not."""
    return any(COMMIT_WORD.search(clause) and not INSTALL_REFUSAL.search(clause) for clause in CLAUSE.split(words))


def changed_files(root: str) -> list[str] | None:
    """Every path `git status` reports as changed in the worktree (staged, unstaged and untracked), or None."""
    import subprocess
    try:
        out = subprocess.run(['git', '--no-optional-locks', '-C', root, 'status', '--porcelain=v1', '-z',
                              '--untracked-files=all'],
                             capture_output=True, timeout=15)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if out.returncode:
        return None
    files, parts = [], out.stdout.decode('utf-8', errors='replace').split('\0')
    i = 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        files.append(entry[3:])
        if entry[0] in 'RC' or entry[1] in 'RC':  # a rename or copy also names its source
            if i < len(parts) and parts[i]:
                files.append(parts[i])
            i += 1
    return files


def lightweight_commit_problem(target: tuple[str, str, str], state: ScanState, root: str, listed: set[str],
                               line: str = 'Lightweight edit') -> str | None:
    """Putten (2026-11-07): None when this `git commit` only commits the recorded lightweight files (plus task records)
    and the owner's latest message asks for it, otherwise why not. Push, amend and other git writes are never covered.
    `line` names the checkpoint line in the messages: the small-change route (H4) uses the same rule."""
    kind, _where, label = target
    if kind != 'git' or label != '`git commit`':
        return (f'its `- {line}:` line covers file edits and, when the owner asks for it, a `git commit` of '
                f'only those files; {label} still needs implementation approval')
    if not owner_asks_commit(state.get('last_words', '')):
        return (f'its `- {line}:` line allows a `git commit` of those files only when the owner\'s latest '
                'message asks for the commit. Ask the owner whether to commit; their reply is enough')
    files = changed_files(root)
    if files is None:
        return f'the gate could not list the changed files in {root} with `git status`'
    extra = [f for f in files if key(slash(f)) not in listed and not re.match(r'docs/plans/', slash(f), re.I)]
    if extra:
        shown = ', '.join(extra[:8]) + (' …' if len(extra) > 8 else '')
        return (f'these changed files are not on its `- {line}:` line: {shown}. If they belong to the '
                f'{line.lower()}, add them to that line; otherwise commit only the listed files or get implementation '
                'approval')
    return None


def report_file(folder: Path | None, name: str) -> Path | None:
    for path in ((folder / 'reviews' / name, folder / name) if folder else ()):
        if path.is_file():
            return path
    return None


def report_check(state: ScanState, task: str, name: str, answer: int, folder: Path | None) -> str:
    """'' when the owner's answer at `answer` covers the exact bytes shown: the fingerprint recorded before the report's
    last presentation before that answer, the same at the answer, and the same now. Otherwise why not."""
    report_key = name.lower()
    shown = [n for n in state.get('shown_at', {}).get(task, {}).get(report_key, []) if n < answer]
    if not shown:
        return f'{name} was not presented before that answer'
    roots = [root for n, root in state.get('shown_roots', {}).get(task, {}).get(report_key, []) if n == shown[-1]]
    if folder is None or not roots or key(roots[-1]) != key(slash(str(folder.parents[2]))):
        return f'{name} was presented for a different or unknown workspace; copied task records do not transfer approval'
    prints = state.get('fingerprints', {}).get(task, {}).get(report_key, [])
    before = [sha for n, sha in prints if n < shown[-1]]
    if not before:
        return f'no fingerprint of {name} was recorded before it was presented (an older session, another host or a report not read or written by a tool)'
    sha = before[-1]
    if any(other != sha for n, other in prints if shown[-1] < n < answer):
        return f'{name} changed after it was presented'
    after = min((n for n, *_ in state['users'] if n > answer), default=None)
    replies = [other for n, other in state.get('replies', {}).get(task, {}).get(report_key, []) if n > answer and (after is None or n < after)]
    if not replies:
        return f'no fingerprint of {name} was recorded with that answer'
    if replies[0] != sha:
        return f'{name} changed between its presentation and that answer'
    path = report_file(folder, name)
    try:
        if not path or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            return f'{name} is not the report that was approved (its content changed)'
    except OSError:
        return f'{name} cannot be read'
    return ''


def no_report_route(quote: str, state: ScanState, task: str) -> bool:
    """The approval needs no report bytes: the quoted answer declines the report, or (T7, P1/P2) another owner message
    of the task did."""
    return bool(NO_REPORT.search(quote)) or report_waived(state, task)


def chat_shown(state: ScanState, task: str, revision: int, single: bool, kind: Literal['chat_presented', 'chat_roots'] = 'chat_presented'):
    """When the revision was presented in chat. T7 (P3): with exactly one plan revision in the task's checkpoint
    (`single`), a chat presentation that names the plan and the task path but no revision presents that revision."""
    shown = state.get(kind, {}).get(task, {})
    found = shown.get(str(revision))
    if found is None and single:
        found = shown.get('*')
    return found


def consent_at(quote: str, state: ScanState, task: str, reports: tuple[str, ...] = (), revisions: tuple[int, ...] = (),
               folder: Path | None = None, why: list | None = None, used: list | None = None,
               single: bool = False, waiver: bool = True) -> int | None:
    """Where the whole real answer came after this report was shown, for the exact report bytes (report_check), or None.
    This checks provenance, not semantic intent or the truth/completeness of the agent-written scope record.
    A report waiver from another owner message (T7) adds the chat route; it never removes the report route, so the
    report route is tried again when the chat route finds nothing (`waiver=False`)."""
    if waiver and not reports and not NO_REPORT.search(quote) and report_waived(state, task):
        chat = _consent_at(quote, state, task, reports, revisions, folder, why, used, single, True)
        return chat if chat is not None else _consent_at(quote, state, task, reports, revisions, folder, why, used,
                                                         single, False)
    return _consent_at(quote, state, task, reports, revisions, folder, why, used, single, waiver)


def _consent_at(quote: str, state: ScanState, task: str, reports: tuple[str, ...], revisions: tuple[int, ...],
                folder: Path | None, why: list | None, used: list | None, single: bool, waiver: bool) -> int | None:
    start = presentation_start(quote, state, task, reports, revisions, single, waiver)
    if start is None:
        return None
    wanted = bare(clean(quote))
    for n, words, truncated, _kind in state['users']:
        if n <= start or bare(words) != wanted or truncated:
            continue
        if revoked_after(state, task, n):
            if why is not None:
                why.append('a later real user message withdraws it')
            continue  # a later real withdrawal applies in this session too
        if not reports and (no_report_route(quote, state, task) if waiver else NO_REPORT.search(quote)):
            roots = state.get('chat_roots', {}).get(task, {})
            before = [[root for at, root in (roots.get(str(rev)) or (roots.get('*', []) if single else [])) if at < n]
                      for rev in revisions]
            if folder is None or any(not seen or seen[-1] != key(slash(str(folder.parents[2]))) for seen in before):
                continue
            return n  # the owner skipped the report: a chat-presented revision has no report bytes to compare
        names = reports or tuple(sorted((r for r, at in state.get('shown_at', {}).get(task, {}).items() if any(m < n for m in at)),
                                        key=lambda r: max(m for m in state['shown_at'][task][r] if m < n))[-1:])
        problems = [p for p in (report_check(state, task, name, n, folder) for name in names) if p] if names \
            else ['no report was presented before that answer']
        if not problems:
            if used is not None:
                used.extend(names)
            return n
        if why is not None:
            why.append(problems[0])
    return None


def presentation_start(quote: str, state: ScanState, task: str, reports: tuple[str, ...], revisions: tuple[int, ...],
                       single: bool = False, waiver: bool = True) -> int | None:
    shown = state.get('report_presented', {}).get(task, {})
    if reports:
        if any(name.lower() not in shown for name in reports):
            return None
        start = max(shown[name.lower()] for name in reports)
    elif no_report_route(quote, state, task) if waiver else NO_REPORT.search(quote):
        times = [chat_shown(state, task, revision, single) for revision in revisions]
        start = max(times) if times and all(n is not None for n in times) else None
    else:
        start = state['presented'].get(task)
    return start


WAITING_APPROVAL = re.compile(r'\b(?:approval|implementation|decision)\s+(?:(?:is|remains?|still)\s+)*'
                              r'(?:pending|awaiting)\b|\b(?:pending|awaiting)\s+(?:approval|permission|decision)\b', re.I)
REFUSED_APPROVAL = re.compile(r'\b(?:not|never|no)\s+(?:yet\s+)?approved\b|\bunapproved\b', re.I)


def revoked_after(state: ScanState, task: str, after: int = -1) -> bool:
    """A withdrawal belongs to the task active/named at that actual user message."""
    return any(n > after and state.get('user_tasks', {}).get(str(n), '*') in (task, '*')
               and REVOKED.search(words) for n, words, _t, _k in state.get('users', []))


def earlier_consent(transcript: Path, quote: str, task: str, cwd: str, reports: tuple[str, ...] = (),
                    revisions: tuple[int, ...] = (), budget: float = 2.5, folder: Path | None = None,
                    recorded: frozenset = frozenset(), current: ScanState | None = None,
                    used: list | None = None, single: bool = False) -> tuple[bool, str]:
    """The same test in sibling transcripts (earlier sessions of this project) that name this task's folder, and why an
    approval found there does not carry over: the report bytes differ from those presented and approved (report_check),
    a later revocation, a later stop without a continuation since, or a later restriction the checkpoint does not record."""
    if current and revoked_after(current, task):
        return False, 'a real user message in the current session withdraws that approval'
    started = time.monotonic()
    try:
        siblings = sorted((p for p in transcript.parent.glob('*.jsonl') if p != transcript),
                          key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return False, ''
    note = ''
    for sibling in siblings:
        if time.monotonic() - started > budget:
            break
        try:
            if task.encode('utf-8') not in sibling.read_bytes():
                continue
            state = scan(sibling, cwd)
        except (OSError, ValueError):
            continue
        why: list[str] = []
        names: list[str] = []
        at = consent_at(quote, state, task, reports, revisions, folder, why, names, single)  # same task, bytes, revision
        if at is None:
            note = note or (f'in an earlier session, {why[0]}' if why else '')
            continue
        later = later_problem(state, at, task, current, recorded)
        if later:
            return False, later
        if used is not None:
            used.extend(names)
        return True, ''
    return False, note


def later_problem(state: ScanState, at: int, task: str, current: ScanState | None, recorded: frozenset) -> str:
    """Why an approval found at message `at` of an earlier session no longer holds: a later withdrawal, a stop with no
    continuation since (there or in the current session), or a later restriction the checkpoint does not record."""
    later = [(n, words) for n, words, _t, _k in state['users'] if n > at
             and state.get('user_tasks', {}).get(str(n), '*') in (task, '*')]
    for n, words in later:
        if REVOKED.search(words):
            return f'a later message in that session withdraws it ("{words[:120]}")'
    intents = state.get('intents', {})
    said = lambda n, w: intents[str(n)] if str(n) in intents else control_intent(w)
    stopped = [n for n, words in later if said(n, words) == 'pause']
    current_intents = current.get('intents', {}) if current else {}
    current_tasks = current.get('user_tasks', {}) if current else {}
    current_users = current.get('users', []) if current else []
    if stopped and not any(n > stopped[-1] and said(n, w) == 'resume' for n, w in later) \
            and not any((current_intents.get(str(_n)) if str(_n) in current_intents
                         else control_intent(w)) == 'resume'
                        and current_tasks.get(str(_n), '*') in (task, '*')
                        for _n, w, _t, _k in current_users):
        return 'that session was stopped after the approval and nobody has asked to continue since'
    for n, words in later:
        if RESTRICTS.search(words) and bare(words) not in recorded:
            return f'a later message in that session may restrict it and is not recorded ("{words[:120]}")'
    return ''


def earlier_small_yes(transcript: Path, quotes: list[str], task: str, cwd: str, files: list[str], description: str,
                      current: ScanState, recorded: frozenset, budget: float = 2.5) -> bool:
    """T7 (P5): the small change's quoted yes, given in an earlier session after the same offer (same files and
    description), carries over unless later_problem finds a withdrawal, stop or unrecorded restriction."""
    if revoked_after(current, task):
        return False
    started = time.monotonic()
    try:
        siblings = sorted((p for p in transcript.parent.glob('*.jsonl') if p != transcript),
                          key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return False
    for sibling in siblings:
        if time.monotonic() - started > budget:
            break
        try:
            if task.encode('utf-8') not in sibling.read_bytes():
                continue
            state = scan(sibling, cwd)
        except (OSError, ValueError):
            continue
        root = key(Project(cwd).root)
        if small_yes_problem(quotes, state, task, files, description, root) is not None:
            continue
        start = small_offer_start(state, task, files, description, root)
        return start is not None and not later_problem(state, start, task, current,
                                 recorded)
    return False


def revision_numbers(text: str) -> list[int]:
    return [int(a or b) for a, b in REVISION.findall(text)]


class RecordFix(str):
    """A block caused by how the agent wrote the record, not by missing consent (Putten, 2026-11-07): the message says
    what to fix so the owner is not asked to approve again."""


RECORD_EXAMPLE = '`- Approval (gate two): r1 approved, <date>, no report: "<the owner\'s whole message>"`'


def unmatched_quote(quote: str, state: ScanState, task: str, reports: tuple[str, ...], revisions: tuple[int, ...],
                    single: bool = False) -> str | None:
    """Why a quoted answer was not found, when the cause is known: the quote is only part of a real message given after
    the plan was shown (a record fix), or the matching message came before any presentation (missing consent)."""
    wanted, start = bare(clean(quote)), presentation_start(quote, state, task, reports, revisions, single)
    users = [(n, bare(words)) for n, words, truncated, _kind in state['users'] if not truncated]
    if start is not None:
        longer = [words for n, words in users if n > start and wanted and words.startswith(wanted) and words != wanted]
        if longer and not any(words == wanted for n, words in users if n > start):
            return RecordFix(f'quotes "{quote}", but that is only part of the owner\'s whole message after the plan was '
                             f'shown: "{longer[-1][:600]}". Quote that whole message, with all its conditions, then '
                             'retry; do not ask the owner again')
    exact = [n for n, words in users if words == wanted]
    if exact and (start is None or all(n <= start for n in exact)):
        chat = not reports and no_report_route(quote, state, task)
        shown = (f'names its report path docs/plans/{task}/reviews/<file>.html' if not chat
                 else f'contains the word plan, the task path docs/plans/{task} and the revision '
                      f'r{max(revisions) if revisions else "<N>"}')
        when = 'it came before the plan for this task was presented' if start is not None else \
            'the gate found no presentation of this task\'s plan in this session'
        if start is None and chat and state.get('chat_presented', {}).get(task, {}).get('*') is not None:
            # T7 (N1): say exactly what was missing, so the agent does not misdiagnose its own presentation.
            when = (f'your message that showed this task\'s plan named no revision, and the checkpoint names more than '
                    f'one revision, so the gate cannot tell which plan was shown (it needs r'
                    f'{max(revisions) if revisions else "<N>"} in that message)')
        return (f'quotes "{quote}", a real message from the owner, but {when}. A plan counts as shown when one '
                f'message of yours {shown} (markdown emphasis is fine). An answer given before that cannot approve '
                'it: present the plan that way, ask the owner, then quote their new answer')
    return None


def refuses(quotes: list[str]) -> bool:
    """A quoted answer that refuses or delays rather than approves."""
    return any(clean(q) in {'no', 'nope', 'not yet', 'not now', 'nee', 'niet', 'decline', 'hold off',
                            'pending', 'awaiting', 'proposed', 'not waived', 'not given'}
               or REVOKED.search(clean(q)) or WAITING_APPROVAL.search(q)
               or REFUSED_APPROVAL.search(q) for q in quotes)


def small_change(text: str, root: str) -> tuple[list[str] | None, str]:
    """H4 (R11): the files of a valid `- Small change: <files> — <what changes>` checkpoint line, as lowercase
    repository-relative paths. (None, why) for an invalid line, which then counts as absent; (None, '') for none.
    Valid files are comma-separated, repository-relative, existing files: no folder, wildcard or `..`."""
    found = SMALL_LINE.search(text)
    if not found:
        return None, ''
    names = small_files(found.group(1))
    if not names:
        return None, 'it names no files'
    for name in names:
        if re.search(r'[*?\[\]{}]', name):
            return None, f'{name} is a wildcard'
        if is_absolute(name) or name.startswith('~') or '..' in name.split('/'):
            return None, f'{name} is not a repository-relative path'
        path = Path(root or '.') / name
        if name.endswith('/') or path.is_dir():
            return None, f'{name} is a folder'
        if not path.is_file() and not (TEST_FILE.search(name) and path.parent.is_dir()):
            return None, f'{name} does not exist (a small change adds no file except a new test file)'
    return [key(n) for n in dict.fromkeys(names)], ''


# T7 (P10): the one kind of file a small change may add, so it can carry its regression test.
TEST_FILE = re.compile(r'(?:^|/)(?:tests?|__tests__|spec)/[^/]+$|(?:^|/)test_[^/]+\.py$'
                       r'|[^/]+[._-](?:test|spec)\.[A-Za-z0-9]+$|[^/]+Test\.(?:php|java|kt|cs)$', re.I)


def small_offer_start(state: ScanState, task: str, files: list[str], description: str, root: str | None = None) -> int | None:
    """The first offer, shown while this task was current, whose `Small change:` line lists exactly the same file set
    (order and spacing ignored) and the same description (SP8, whitespace-normalized) as the checkpoint line. A line
    edited later to add a file or change what changes needs a new offer. With `root`, only an offer shown in that
    project root counts (T7: an earlier session's offer in another checkout never authorises this one)."""
    wanted = sorted(set(files))
    starts = [row[0] for row in state.get('small_shown', {}).get(task, [])
              if row[1] == wanted and row[2] == description and (root is None or (len(row) > 3 and row[3] == root))]
    return min(starts) if starts else None


class Reconfirm(str):
    """SP2: the Approval line records a yes that this session cannot see (often one given in an earlier session). The
    refusal asks for a new yes on a separate Reconfirmed line, so the original quote stays as recorded."""


def small_yes_problem(quotes: list[str], state: ScanState, task: str, files: list[str], description: str,
                      root: str | None = None) -> str | None:
    """Why these quotes are not each the whole of a real user message after this session's offer of the same file set
    and description, given while this task was current (T7) and not withdrawn since, or None."""
    start = small_offer_start(state, task, files, description, root)
    if start is None:
        return (f'no message of yours in this session says "Small change:" with every listed file '
                f'({", ".join(files)}) and the same description as the checkpoint line ("{description[:160]}"), so '
                'the owner was not shown this change')
    for quote in quotes:
        wanted = bare(clean(quote))
        if not any(n > start and bare(words) == wanted and not truncated and not revoked_after(state, task, n)
                   and state.get('user_tasks', {}).get(str(n)) == task
                   for n, words, truncated, _kind in state['users']):
            return (f'it quotes "{quote}", but no real user message after your "Small change:" message is exactly '
                    'those words and still stands')
    return None


def small_approval_problem(text: str, state: ScanState, task: str, files: list[str], transcript: Path | None = None,
                           cwd: str = '') -> str | None:
    """Why the Approval line does not carry the owner's yes to this small change, or None. The yes must be the whole of
    a real user message after the offer, not withdrawn since; stop and pause handling stay in judge(). A later session
    cannot see the original yes: a `- Reconfirmed (gate two): small change, <date>: "<words>"` line that passes the
    same test stands in for it while the Approval line still says approved (SP2). Returns a Reconfirm then."""
    found = APPROVAL.search(text)
    if not found:
        return 'the checkpoint has no `- Approval:` line quoting the owner\'s yes'
    line = found.group(1).strip()
    marker = QUOTE.sub('', line)
    if NEGATIVE.search(marker) or not POSITIVE.search(marker):
        return f'the Approval line does not say outside the quotes that the small change is approved (`{line[:160]}`)'
    quotes = [a or b for a, b in QUOTE.findall(line) if re.search(r'\w', a or b)]
    if not quotes:
        return 'the Approval line quotes none of the owner\'s words'
    if refuses(quotes):
        return 'the Approval line quotes a refusal or delay'
    small = SMALL_LINE.search(text)
    if small is None:
        return 'the checkpoint has no small change description'
    description = small_description(small.group(1))
    why = small_yes_problem(quotes, state, task, files, description)
    if why is None:
        return None
    recorded = frozenset(bare(clean(a or b)) for a, b in QUOTE.findall(text))
    if transcript is not None and earlier_small_yes(transcript, quotes, task, cwd, files, description, state, recorded):
        return None  # T7 (P5): approved in an earlier session and still standing
    for again in RECONFIRMED.finditer(text):
        if not re.search(r'\bsmall change\b', QUOTE.sub('', again.group(1)), re.I):
            continue  # a report revision's confirmation, not this route's
        said = [a or b for a, b in QUOTE.findall(again.group(1)) if re.search(r'\w', a or b)]
        if said and not refuses(said) and small_yes_problem(said, state, task, files, description) is None:
            return None
    return Reconfirm(why)


def small_route_problem(target: tuple[str, str, str], files: list[str], text: str, state: ScanState, task: str,
                        root: str, transcript: Path | None = None, cwd: str = '') -> str | None:
    """A write under a valid Small change line in a task without a plan report: only the listed existing files, and
    only after the owner's quoted yes. Git writes need the same yes; their files are separate path targets (H3)."""
    kind, where, label = target
    full = ('Switch to the full route: agree the behavior (workflow-clarify), then render and present the plan report '
            '(workflow-specify) and get it approved.')
    if (kind == 'path' and DELETING in label) or (kind == 'git' and label.startswith('`git rm`')):
        return f"workflow-axa: {label} is refused in task {task}: a small change never deletes a file. {full}"
    if (kind == 'path' and MOVING in label) or (kind == 'git' and label.startswith('`git mv`')):
        return f"workflow-axa: {label} is refused in task {task}: a small change never moves or renames a file. {full}"
    if kind == 'path' and (key(relative(where, root)) not in files
                           or not (Path(where).is_file() or TEST_FILE.search(relative(where, root)))):
        return (f"workflow-axa: {label} is not covered by the current task {task}: its `- Small change:` line lists only "
                f"{', '.join(files)}, and a small change adds no file except a listed new test file. {full}")
    if kind not in ('path', 'git'):
        return (f"workflow-axa: {label} cannot be matched to the files of the `- Small change:` line of task {task}. "
                f"{full}")
    if kind == 'git' and not label.endswith(GIT_FILE_WRITE):
        # Commit, push and every other git write that is not a file write: the Lightweight-edit rule exactly. The
        # quoted yes alone never allows them; a commit also needs the owner's latest message to ask for it.
        light = lightweight_commit_problem(target, state, root, set(files), 'Small change')
        if light:
            return f"workflow-axa: {label} is not covered by the small change in task {task}: {light}."
    why = small_approval_problem(text, state, task, files, transcript, cwd)
    if isinstance(why, Reconfirm):
        return (f"workflow-axa: {label} needs the owner's yes to the small change in task {task}: {why}. If the owner "
                "approved it in an earlier session, show the same \"Small change:\" line again in one message and ask "
                "the owner, then add their whole new answer on a separate line: "
                "`- Reconfirmed (gate two): small change, <date>: \"<the owner's whole answer>\"`. Keep the "
                f"`- Approval:` line as it is: never change the original Approval quote. {full}")
    if why:
        return (f"workflow-axa: {label} needs the owner's yes to the small change in task {task}: {why}. Show the change "
                "in one message that says \"Small change:\" and names every listed file, ask the owner, then quote their "
                f"whole answer on the `- Approval:` line. {full}")
    return None


def small_marked(text: str) -> bool:
    """T7 (P10): the Approval line records the small change outside its quotes and names no report. D46 stays: an
    Approval line naming a report (even a missing one) never opens the small route."""
    approval = APPROVAL.search(text)
    marker = QUOTE.sub('', approval.group(1)) if approval else ''
    return bool(re.search(r'\bsmall change\b', marker, re.I)) and not re.search(r'\.html\b', marker, re.I)


def has_plan_report(folder: Path) -> bool:
    """Whether the task folder or its reviews/ folder holds an .html report. The small route needs neither (D46)."""
    try:
        return any([*folder.glob('*.html'), *(folder / 'reviews').glob('*.html')])
    except OSError:
        return False


def approval_problem(text: str, state: ScanState, task: str, transcript: Path, cwd: str, folder: Path | None = None,
                     used: list | None = None) -> str | None:
    """Why the checkpoint's Approval line does not authorise implementation, or None. `used` collects the reports whose
    approved bytes were verified."""
    found = APPROVAL.search(text)
    if not found:
        return 'has no `- Approval:` line'
    line = found.group(1).strip()
    # The checkpoint status and the verbatim answer are separate fields. A later
    # acceptance gate can remain pending inside an implementation approval.
    marker = QUOTE.sub('', line)
    if NEGATIVE.search(marker):
        return f'does not approve a revision (`{line[:160]}`)'
    if not POSITIVE.search(marker):
        return RecordFix(f'does not say outside the quotes that a revision is approved (`{line[:160]}`). Write the '
                         f'status outside the quotes and the owner\'s words inside them, for example {RECORD_EXAMPLE}. '
                         'If the owner already approved after the plan was shown, do not ask the owner again')
    reports = tuple(re.findall(r'([\w.-]+\.html)\b', line))
    revisions = revision_numbers(line)
    other_revisions = [r for other in text.splitlines() if other.strip() != found.group(0).strip()
                       for r in revision_numbers(other)]
    if not revisions and not reports and (any(NO_REPORT.search(a or b) for a, b in QUOTE.findall(line))
                                          or report_waived(state, task)):
        return RecordFix('names no revision. A plan shown in chat without a report is identified by the revision you '
                         f'showed; write it outside the quotes, for example {RECORD_EXAMPLE}. If the owner already '
                         'approved after the plan was shown, do not ask the owner again')
    if not revisions:
        # A legacy report can be the immutable scope identity. The complete real
        # answer must still follow that exact report's presentation below.
        marker = re.sub(r'[\w./-]+\.html\b', '', QUOTE.sub('', line))
        if not re.search(r'\blegacy\b', marker, re.I) or len(set(reports)) != 1:
            return ('has no explicit revision or reconciled legacy report identity; use the resume skill to inspect '
                    'the original report, full user answer and current scope. Record legacy only when those '
                    'establish the same unchanged scope; otherwise ask through workflow-clarify/workflow-specify. '
                    'Do not invent a revision or edit or disable the hook')
        if other_revisions:
            return ('names only a legacy report but the checkpoint also names a revision; reconcile that scope '
                    'through the resume skill, then clarify/specify only the unresolved part')
    elif other_revisions and max(other_revisions) > max(revisions):
        return f'approves r{max(revisions)}, but the checkpoint names revision r{max(other_revisions)}, which it does not approve'
    quotes = [a or b for a, b in QUOTE.findall(line) if re.search(r'\w', a or b)]
    if not quotes:
        return 'quotes none of the user\'s words; record their approval in double quotes, exactly as they wrote it'
    if refuses(quotes):
        return 'quotes an explicit refusal or delay, not implementation approval'
    recorded = frozenset(bare(clean(a or b)) for a, b in QUOTE.findall(text))
    notes = []
    single = len(set(revisions) | set(other_revisions)) == 1  # T7 (P3): exactly one plan revision in the checkpoint

    def holds(quote: str) -> bool:
        why: list[str] = []
        if consent_at(quote, state, task, reports, tuple(revisions), folder, why, used, single) is not None:
            return True
        notes.extend(why)
        ok, note = earlier_consent(transcript, quote, task, cwd, reports, tuple(revisions), folder=folder,
                                   recorded=recorded, current=state, used=used, single=single)
        if note:
            notes.append(note)
        return ok

    missing = [q for q in quotes if not holds(q)]
    if not missing:
        return None
    # The original quote stays as recorded; a later confirmation of the same revision and report sits on its own line.
    for again in RECONFIRMED.finditer(text):
        line_again = again.group(1)
        said = [a or b for a, b in QUOTE.findall(line_again) if re.search(r'\w', a or b)]
        if said and set(revision_numbers(line_again)) == set(revisions) and set(re.findall(r'([\w.-]+\.html)\b', line_again)) <= set(reports) \
                and all(holds(q) for q in said):
            return None
    report = f'docs/plans/{task}/reviews/{reports[0]}' if reports else f'the r{max(revisions)} plan' if revisions else 'the plan'
    fingerprint_gap = next((note for note in notes if 'no fingerprint of ' in note), None)
    if fingerprint_gap:
        return (f'cannot verify report evidence: {fingerprint_gap}. Check the active hook registration before '
                'requesting approval again: it must run phase_gate.py on PostToolUse and UserPromptSubmit from '
                'the same plugin root as PreToolUse. If the registration is old, missing or uncertain, restart '
                'Claude Code with one verified plugin source. Do not keep asking for the same approval in this '
                f'session. After recovery, read and present {report}, obtain the real answer, and preserve it on '
                'a separate Reconfirmed (gate two) line. Keep existing approval records and edits intact')
    known = unmatched_quote(missing[0], state, task, reports, tuple(revisions), single)
    if known:
        return known
    why = f' ({notes[0]})' if notes else ''
    return (f'quotes "{missing[0]}", but no user message given after this task\'s plan was presented contains those '
            f'words as the whole message or whole selected answer, in this session or an earlier one{why}. Keep all '
            'conditions; do not quote only its start. Approval comes from the user: present the plan, ask them, then quote '
            f'their exact words. To reconfirm a resumed task, keep this Approval line unchanged, read {report} whole by '
            'that path (this records its fingerprint), name that path in your reply, ask whether it still holds as approved, '
            'and record their exact answer on a separate '
            f'`- Reconfirmed (gate two): r{max(revisions) if revisions else "<N>"}, <date>: "<their words>"` line')


def report_problem(folder: Path, text: str, waived: bool = False) -> str | None:
    """Live rounds w2/w3: an Approval line was answered with no plan report. Approval needs the HTML report in
    task folder or `reviews/`, and the very report the Approval line names when it names one. An Approval line that
    records the user's "no report", or (T7) a task whose owner declined the report in another message (`waived`),
    needs none; approval_problem still checks its quoted words as consent."""
    found = APPROVAL.search(text)
    if found and (waived and not re.findall(r'([\w.-]+\.html)\b', found.group(1))
                  or any(NO_REPORT.search(a or b) for a, b in QUOTE.findall(found.group(1)))):
        return None  # approval_problem still verifies the complete quoted user answer
    named = re.findall(r'([\w.-]+\.html)\b', found.group(1)) if found else []
    try:
        # The project's review folder, else reviews/ (VISUAL-REVIEW); loop w6: Altinstar keeps them in the task folder.
        reports = {p.name.lower() for p in [*folder.glob('*.html'), *(folder / 'reviews').glob('*.html')]}
    except OSError:
        reports = set()
    if not reports:
        return 'no plan report (no .html file in the task folder or its reviews/ folder)'
    missing = [name for name in named if name.lower() not in reports]
    if missing:
        return f'no plan report named {missing[0]} in the task folder, although the Approval line names it'
    return None


MANIFEST = re.compile(r'<script type="application/json" id="report-manifest">(.*?)</script>', re.S)


def report_write_paths(folder: Path, reports: list[str]) -> tuple[list[str], str | None]:
    """The explicit `write_paths` of these reports (render_report.py manifest), and the name of a report that lists
    them in an unreadable form (None when all are readable). Reports without a manifest add nothing."""
    allowed: list[str] = []
    for name in dict.fromkeys(reports):
        path = report_file(folder, name)
        try:
            found = MANIFEST.search(path.read_text(encoding='utf-8')) if path else None
            listed = json.loads(found.group(1)).get('write_paths') if found else None
        except (OSError, ValueError, AttributeError):
            listed = None
        if listed is None:
            continue
        if not isinstance(listed, list) or not all(isinstance(p, str) and p.strip() for p in listed):
            return allowed, name
        allowed += [p.strip() for p in listed]
    return allowed, None


def covers(allowed: list[str], where: str, root: str) -> bool:
    rel = key(relative(where, root))
    return any(rel == key(p.rstrip('/')) or (p.endswith('/') and rel.startswith(key(p))) for p in allowed)


def task_plan(task: str, state: ScanState, root: str) -> Path:
    """The task's PLAN.md in this worktree, or where the session wrote its records for a task that spans several
    repositories (Core plus client and module repos). A linked worktree of the same repository never borrows another
    worktree's records."""
    plan = Path(root or '.') / 'docs' / 'plans' / task / 'PLAN.md'
    home = state.get('task_roots', {}).get(task)
    if not plan.is_file() and home and common_dir(home) != common_dir(root):
        plan = Path(home) / 'docs' / 'plans' / task / 'PLAN.md'
    return plan


def approved_write_paths(task: str, state: ScanState, root: str, project: 'Project', transcript: Path) -> list[str]:
    """The write_paths a task's valid approval grants, or [] when it has no valid approval, no plan report, no
    write_paths or an unreadable list. Used only to narrow the task-switch stop (H3), never to grant a write."""
    plan = task_plan(task, state, root)
    try:
        text = checkpoint(plan.read_text(encoding='utf-8', errors='replace'))
    except OSError:
        return []
    used: list[str] = []
    if report_problem(plan.parent, text, report_waived(state, task)) or approval_problem(text, state, task, transcript, project.cwd, plan.parent,
                                                            used):
        return []
    allowed, bad = report_write_paths(plan.parent, used)
    return [] if bad else allowed


def scope_problem(target: tuple[str, str, str], root: str, folder: Path, reports: list[str]) -> str | None:
    """The approved report's explicit `write_paths` (render_report.py manifest) bound file writes; reports without
    them keep approval-only behaviour. Git and unresolved shell writes are not path-checked."""
    kind, where, label = target
    if kind != 'path' or not reports:
        return None
    allowed, bad = report_write_paths(folder, reports)
    if bad:
        return (f"workflow-axa: {label} cannot be checked against the approved plan: {bad} lists its write paths in "
                "an unreadable form. Re-render the plan with explicit `write_paths` and ask the owner to approve it.")
    if not allowed:
        return None  # an older report without write paths: approval-only, as before
    if covers(allowed, where, root):
        return None
    return (f"workflow-axa: {label} is outside the files the approved plan may change ({', '.join(allowed)}). If this "
            "work needs another file, or the owner's approval narrowed the scope, update the plan's write paths in a new "
            "revision, present it and get it approved before this edit. Task records and .artifacts stay writable.")


def authority_problem(target: tuple[str, str, str], state: ScanState, project: Project, transcript: Path) -> str | None:
    kind, where, label = target
    root = project.root_of(where) if where else project.root
    try:
        existing = sorted(p.parent.name for p in (Path(root or '.') / 'docs' / 'plans').glob('*/PLAN.md'))
    except OSError:
        existing = []
    if not state['tasks'] and existing:
        # P1 live test: a resumed session was told to start workflow-clarify although its task folder existed.
        shown = ', '.join(existing[:5]) + (' …' if len(existing) > 5 else '')
        return (f"workflow-axa: {label} cannot be matched to a task's approval yet: this session has not written a task "
                f"record or had a task folder named by the user. Existing tasks here: {shown}. If you are resuming one, "
                "update its records first (for example the checkpoint in docs/plans/<task>/PLAN.md); its recorded "
                "approval is then checked, including the owner's answer in earlier sessions. For new work, invoke "
                "workflow-clarify. Task records stay writable.")
    if not state['tasks']:
        return (f"workflow-axa: this session started /workflow, but it has not written or named a task folder "
                f"(docs/plans/<task>/), so there is no recorded approval for {label}. Invoke workflow-clarify now: it "
                "writes the task folder and, for a small settled change, asks both gates in one message. A reply like "
                "\"do it\" or \"push when done\" after an investigation starts clarify; it is not approval of an unseen "
                "plan. A lightweight edit (no behavior a user or caller can notice) needs a checkpoint line in the task's "
                "PLAN.md naming its files: `- Lightweight edit: <files> — <why>`.")
    task, changed_at = state['tasks'][-1]
    # The task that was current when the user last spoke. A handoff note to another task followed by a record of the
    # same task again is no switch (Putten, 2026-11-07).
    then = next((name for name, at in reversed(state['tasks']) if at <= state['last_user']), None)
    if len(state['tasks']) > 1 and changed_at > state['last_user'] and then != task:
        # H3 (Q17, D36): a note in another approved task's records does not stop a file write that only the earlier
        # task's approved write_paths cover. Both tasks need explicit write_paths; the write is then judged in full
        # against the earlier task below. Every other case keeps the stop.
        mine = approved_write_paths(then, state, root, project, transcript) if then and kind == 'path' else []
        theirs = approved_write_paths(task, state, root, project, transcript) if mine else []
        if mine and theirs and covers(mine, where, root) and not covers(theirs, where, root):
            task = then
        elif then and kind == 'git' and any(name == task and at <= state['last_user'] for name, at in state['tasks']):
            # T7 (N4, interim until the offer model): a note written to a task that was already in this session before
            # the owner's last message does not move a git write away from the task current at that message. A task
            # first recorded after that message is new work, so the stop below stays. File writes keep the stop too.
            task = then
        else:
            back = (f" If it belongs to {then}, the task current at the user's last message, write a record of {then} "
                    "(for example its checkpoint) and retry; no reply is needed then.") if then else ''
            return (f"workflow-axa: {label} was stopped because the current task changed to {task} after the user's "
                    f"last message (a write to docs/plans/{task}/ makes it current).{back} If it belongs to {task}, tell "
                    "the user and let them answer before you edit: any reply from them after the switch is enough, and "
                    "they need not type the task name.")
    plan = task_plan(task, state, root)
    try:
        text = checkpoint(plan.read_text(encoding='utf-8', errors='replace'))
    except OSError:
        return (f"workflow-axa: {label} needs the current task's approval, but the current task {task} has no PLAN.md in "
                f"this worktree ({root}). Record the task there, or name the task this change belongs to.")
    listed = lightweight_files(text, root)
    if kind == 'path' and key(relative(where, root)) in listed:
        return None
    light = None
    if listed and kind == 'git':
        light = lightweight_commit_problem(target, state, root, listed)
        if light is None:
            return None
    elif listed and kind == 'path':
        light = (f'its `- Lightweight edit:` line does not list {relative(where, root)}. If this file belongs to the '
                 'lightweight edit (no behavior a user or caller can notice), add it to that line; otherwise it needs '
                 'implementation approval')
    problem = report_problem(plan.parent, text, report_waived(state, task))
    small, ignored = small_change(text, root)
    has_report = has_plan_report(plan.parent)
    # H4: a valid small change in a task folder with no .html report. D46: an Approval line naming a missing report
    # while another report exists keeps the full route. T7 (P10): an Approval line that records the small change
    # ("small change approved ...") keeps the small route even when the folder holds an older report.
    marked = small_marked(text)
    if small is not None and (marked or (problem and not has_report)):
        return small_route_problem(target, small, text, state, task, root, transcript, project.cwd)
    ignored = f" Its `- Small change:` line was ignored: {ignored}." if ignored else ''
    if small is not None and (has_report or not problem):
        # SP4: a valid line that the full route overrides. Say so, or the agent keeps quoting yeses for it.
        why = 'this task has a plan report' if has_report else \
            'its Approval line quotes "no report", which belongs to the full route'
        ignored = f" Its `- Small change:` line is ignored because {why}; use the full route or a new task."
    if problem and light:
        return (f"workflow-axa: {label} is not covered by the current task {task}: {light}. It has no implementation "
                f"approval either ({problem}).{ignored} Do not edit or disable the hook to bypass this block.")
    if problem:
        return (f"workflow-axa: {label} needs implementation approval, but the current task {task} has {problem}."
                f"{ignored} Approval needs the plan report from workflow-specify; if the owner declined a report, the "
                "quoted answer on the Approval line must contain their words for that (for example \"no report\"). For "
                "a change with no behavior a user or caller can notice, record a `- Lightweight edit: <files> — <why>` "
                "line in the checkpoint instead.")
    used: list[str] = []
    problem = approval_problem(text, state, task, transcript, project.cwd, plan.parent, used)
    if not problem:
        missing = agreement_problem(text)
        if missing:
            return (f"workflow-axa: {label} needs the recorded agreement (gate one) as well as the plan approval, but "
                    f"the current task {task} {missing}. Record the owner's agreement answer on the `- Agreement (gate "
                    "one):` line of its checkpoint (workflow-clarify step 4); a single answer that says yes to both "
                    "gates is recorded on both lines. Do not edit or disable the hook to bypass this block.")
        outside = scope_problem(target, root, plan.parent, used)
        return outside + ignored if outside else outside
    if isinstance(problem, RecordFix):
        return (f"workflow-axa: {label} is blocked by how the approval is recorded in the current task {task}: the "
                f"Approval line in {slash(str(plan))} {problem}. Fix the line with record.py set-line, then retry."
                f"{ignored} Do not edit or disable the hook to bypass this block.")
    return (f"workflow-axa: {label} needs implementation approval, and the current task {task} does not have it: the "
            f"Approval line in {slash(str(plan))} {problem}.{ignored} Loading a phase grants nothing by itself. Agree the behavior "
            "(workflow-clarify), approve the plan (workflow-specify), and record the user's answer in quotes on the "
            "`- Approval:` line before requesting the edit. For an older record, use the resume skill to reconcile the "
            "original report, complete answer and scope; ask only where that evidence is insufficient. "
            "Do not edit or disable the hook to bypass this block. Task records, .artifacts and the report stay writable.")


# Report guides (round v3), unchanged


# Project-declared required reads (R10, P69). Optional `<!-- workflow-axa:required-read phases=specify,execute,deliver
# path="tests/README.md" -->` lines in the project root's AGENTS.md/CLAUDE.md name files that must be read whole in the
# current context before those phases start and before a report is validated or rendered while they are loaded.


def deny(reason: str) -> int:
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                             'permissionDecisionReason': reason}}))
    return 0


def judge(event: dict) -> int:
    transcript = str(event.get('transcript_path') or '')
    reads = ReadEvidence(transcript) if transcript else None
    command = str((event.get('tool_input') or {}).get('command', '')) if event.get('tool_name') in SHELLS else ''
    if 'render_report.py' in command and '--help' not in command and transcript:
        try:
            unread = unread_report_guides(Path(transcript), reads)
        except (OSError, ValueError, AttributeError, EvidenceUnavailable):
            unread = []
        if unread:
            return deny("workflow-axa: read these whole before rendering the report, because they set its content and "
                        f"wording: {', '.join(unread)} (under the workflow-axa skills folder). Then render.")
    problem = required_read_problem(event, reads)
    if problem:
        return deny(problem)
    project = Project(str(event.get('cwd') or ''))
    all_targets = targets_of(event)
    direct_records = [t for t in all_targets
                      if event.get('tool_name') in ('Write', 'Edit', 'MultiEdit') and t[0] == 'path'
                      and project.contains(t[1])
                      and re.fullmatch(r'docs/plans/[^/]+/(?:PLAN|TODO|FINDINGS|DECISIONS)\.md',
                                       relative(t[1], project.root_of(t[1])), re.I)]
    if direct_records and transcript:
        try:
            active = scan(Path(transcript), project.cwd)['active']
        except (OSError, ValueError):
            return deny('workflow-axa: the supplied session transcript cannot be read. Direct canonical task-record '
                        'edits remain blocked. Restore transcript access or use the existing record.py helper '
                        'with normal tool permissions; do not bypass a denied helper command.')
        if active:
            return deny(f'workflow-axa: use python -X utf8 -I "{RECORD_TOOL}" for canonical task records. '
                        'Use new for initial creation in an existing directory, or append, batch, set-line or '
                        'replace-section for updates. The helper stays available for planning and stopped-task '
                        'handoff, subject to normal permissions. Do not use Write/Edit/MultiEdit for these records.')
    bulk = bulk_delete(event, all_targets, project) or holder_problem(all_targets, project)
    targets = [t for t in all_targets
               if t[0] not in ('path', 'unplaced') or (t[0] == 'unplaced' and not t[1])
               or (project.contains(t[1]) and not project.is_record(t[1]))
               or (t[0] == 'unplaced' and project.reaches(t[1]) and not project.is_record(t[1]))]
    if (not targets and not bulk) or not transcript:
        return 0  # nothing gated, or no transcript to judge by (documented in SETUP.md)
    path = Path(transcript)
    try:
        state = scan(path, project.cwd)
    except FileNotFoundError:
        return 0
    except (OSError, ValueError):  # R4: every recognised write fails closed, shell writes included
        return deny(f"workflow-axa: the session transcript ({transcript}) could not be read, so the phase gate cannot "
                    f"check the current task's approval for {targets[0][2]}. Project files and git writes stay "
                    "blocked until it can be read; task records, .artifacts and files outside the project stay "
                    "writable.")
    if not state['active']:
        return 0
    registered = next((arg.split('=', 1)[1] for arg in sys.argv[1:]
                       if arg.startswith('--hook-protocol=')), None)
    if registered != HOOK_PROTOCOL:
        return deny(f'workflow-axa: incompatible hook registration protocol {registered}; this script requires '
                    f'{HOOK_PROTOCOL}. Restart Claude Code with one complete verified plugin version. '
                    'Do not retry approval in this mixed session or disable the gate. Read-only work and '
                    'task records remain available.')
    if bulk:
        return deny(bulk)
    task = state['tasks'][-1][0] if state['tasks'] else '*'
    if task in state.get('paused_tasks', {}) or '*' in state.get('paused_tasks', {}):
        return deny("workflow-axa: the user stopped, paused or cancelled this task. Do not start another write. "
                    "Record the handoff only; implementation needs an explicit continuation request.")
    if state['rules']:
        targets = [t for t in targets if t[0] != 'path' or not RULE_FILE.search(t[1])]  # D20: rule-maker writes rules
    for target in targets:
        if target[0] == 'refused':
            return deny(target[2])
        if target[0] == 'unplaced':
            return deny(unplaced_refusal(target[2]))
        if target[0] == 'ambiguous':
            return deny(f"workflow-axa: {target[2]} is relative to a folder set by a shell variable the gate cannot "
                        "resolve, so it cannot tell whether this is a task record. Use an explicit path (or set the "
                        "variable in the same command) and retry.")
        problem = authority_problem(target, state, project, path)
        if problem:
            about_approval = 'approval' in problem and 'current task changed' not in problem
            return deny(problem + (worktree_copy_note(target, state, project) if about_approval else ''))
    return 0


def worktree_copy_note(target: tuple[str, str, str], state: ScanState, project) -> str:
    """T5 of 2026-11-12 (E4, E10, E11): in a linked worktree, say when its copy of the task's PLAN.md differs from the
    main checkout's. The refusal itself is unchanged: a linked worktree never borrows another worktree's records."""
    root = project.root_of(target[1]) if target[1] else project.root
    if not root or not state['tasks']:
        return ''
    try:
        found = re.match(r'\s*gitdir:\s*(.+?)\s*$', (Path(root) / '.git').read_text(encoding='utf-8', errors='replace'))
    except OSError:
        return ''  # no .git file: the main checkout or no repository
    parts = re.split(r'/\.git/worktrees/', absolute(found.group(1), root), maxsplit=1) if found else []
    if len(parts) != 2:
        return ''
    task = state['tasks'][-1][0]
    mine, theirs = (Path(r) / 'docs' / 'plans' / task / 'PLAN.md' for r in (root, parts[0]))
    try:
        if not theirs.is_file() or (mine.is_file() and mine.read_bytes() == theirs.read_bytes()):
            return ''
    except OSError:
        return ''
    return (f" Note: this linked worktree's copy {slash(str(mine))} differs from the main checkout's copy at "
            f"{slash(str(theirs))}. The gate reads approval only from this worktree's own records, so an approval "
            "recorded in the main checkout does not count here: work in the main checkout, or record and present the "
            "approval in this worktree.")


STYLE_FILE = re.compile(r'\.(?:css|scss|sass|less|styl)$', re.I)
STYLE_RULE = re.compile(r'^[^{}\n]*\{[^}\n:]*:[^}\n]*\}|^\s*[\w-]+\s*:\s*[^;{}\n]+;\s*$', re.M)
NOTE_LIMIT = 4_000_000  # characters of old plus new text the style note reads


def markup_names(text: str) -> set[str]:
    """Tag names and class names in markup, to tell a new element or class from reworded text."""
    names = {f'<{m.lower()}' for m in re.findall(r'<\s*([A-Za-z][\w.:-]*)', text)}
    for value in re.findall(r"""\b(?:class|className)\s*=\s*["'{]([^"'}]*)""", text):
        names.update(f'.{c}' for c in value.split())
    return names


def style_notes(event: dict, project, cwd: str) -> list[str]:
    """T4 of 2026-11-12 (owner Q8 a): a note, never a refusal, when an edit adds styling to an application file, or a
    new tag or class to a file of the task's small change. "Adds" means more matches after the edit than before."""
    data = event.get('tool_input') or {}
    if not isinstance(data, dict) or not data.get('file_path') or not event.get('transcript_path'):
        return []
    path = absolute(str(data['file_path']), cwd)
    if not project.contains(path) or project.is_record(path):
        return []
    root = project.root_of(path)
    rel = relative(path, root)
    low = rel.lower()
    if low.endswith(('.md', '.markdown')) or re.search(r'(?:^|/)(?:tests?|__tests__)/', low) \
            or re.search(r'\.(?:test|spec)\.', low):
        return []
    state = scan(Path(str(event['transcript_path'])), cwd)  # first: sessions without the workflow pay nothing more
    if not state['active']:
        return []
    old, new = edit_texts(event, path)
    if old == new or len(old) + len(new) > NOTE_LIMIT:
        return []  # very large texts: no note, rather than a PostToolUse timeout that would drop the fingerprints
    cues = ui_cues()
    styling = [code for code in STYLE_CUES if code in cues
               and len(cues[code].findall(new)) > len(cues[code].findall(old))]
    if STYLE_FILE.search(low) and len(STYLE_RULE.findall(new)) > len(STYLE_RULE.findall(old)):
        styling.insert(0, 'stylesheet rule')
    added_markup = markup_names(new) - markup_names(old)
    if not styling and not added_markup:
        return []
    notes = []
    if styling:
        notes.append(f'workflow-axa note: the edit adds styling to {rel} ({", ".join(dict.fromkeys(styling))}). '
                     'DESIGN.md rule 4: reuse an existing class and name it, or ask the owner "I couldn\'t find a '
                     'matching style for [element]. Is there an existing element I should mimic?". This note does '
                     'not block the edit.')
    if added_markup and state['tasks']:
        plan = task_plan(state['tasks'][-1][0], state, root)
        try:
            files, _ = small_change(checkpoint(plan.read_text(encoding='utf-8', errors='replace')), root)
        except OSError:
            files = None
        if files and key(rel) in files:
            notes.append(f'workflow-axa note: the edit adds {", ".join(sorted(added_markup))} to {rel}, a file of this '
                         "task's small change. A small change only rewords, reorders or hides existing elements; a "
                         'new element or class needs the full route. This note does not block the edit.')
    return notes


def fingerprints(event: dict) -> int:
    """Leave report fingerprints in the transcript as hook context (the host records it; the agent cannot write it):
    after a tool call that names a task report (read, written or rendered), and when the owner answers (a typed message
    or an AskUserQuestion answer) for the reports this session has presented for its current task."""
    kind, cwd = event.get('hook_event_name'), str(event.get('cwd') or '')
    project = Project(cwd)
    lines = []
    if kind == 'PostToolUse' and event.get('tool_name') != 'AskUserQuestion':
        data = event.get('tool_input') or {}
        named = [absolute(str(data.get('file_path')), cwd)] if isinstance(data, dict) and data.get('file_path') else []
        if isinstance(data, dict) and event.get('tool_name') in SHELLS:
            named.extend(shell_report_paths(str(data.get('command') or ''), cwd,
                                            event.get('tool_name') == 'PowerShell'))
        for candidate in named:
            path = Path(candidate)
            report = TASK_REVIEW.search(slash(str(path)))
            if report and path.is_file() and project.contains(slash(str(path))):
                lines.append((SHOWN_MARK, f'docs/plans/{report.group(1)}/{"reviews/" if "/reviews/" in slash(str(path)) else ""}'
                              f'{path.name}', path))
    elif kind in ('UserPromptSubmit', 'PostToolUse') and event.get('transcript_path'):
        transcript = Path(str(event['transcript_path']))
        if not transcript.is_file():  # a new session's first prompt comes before the host writes its transcript
            return 0
        state = scan(transcript, cwd)
        if not state['active'] or not state['tasks']:
            return 0
        task = state['tasks'][-1][0]
        for name in state.get('shown_at', {}).get(task, {}):
            roots = state.get('shown_roots', {}).get(task, {}).get(name, [])
            if not roots or not project.contains(roots[-1][1]):
                continue
            folder = Path(roots[-1][1]) / 'docs' / 'plans' / task
            report_path = report_file(folder, name)
            if report_path:
                lines.append((REPLY_MARK, f'docs/plans/{task}/{"reviews/" if report_path.parent.name == "reviews" else ""}{report_path.name}', report_path))
    out = []
    for mark, shown, path in lines:
        try:
            out.append(f'{mark}: {shown} sha256={hashlib.sha256(path.read_bytes()).hexdigest()}')
        except OSError:
            continue
    if kind == 'PostToolUse' and event.get('tool_name') in ('Edit', 'Write', 'MultiEdit'):
        try:
            out.extend(style_notes(event, project, cwd))
        except Exception:  # a missing note never costs the report fingerprints collected above
            pass
    if out:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': kind, 'additionalContext': '\n'.join(dict.fromkeys(out))}}))
    return 0


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(event, dict):
        return 0
    if event.get('hook_event_name') in ('PostToolUse', 'UserPromptSubmit'):
        try:
            return fingerprints(event)
        except Exception as error:  # a fingerprint that cannot be recorded only means a later reconfirmation
            log_event('phase_gate', str(event.get('tool_name') or ''), 'allow', 'fingerprint-error', error)
            return 0
    started = time.monotonic()
    try:
        problem = install_problem(event)
        if problem:
            return deny(problem)
        return judge(event)
    except Exception as error:  # R4: a bug here must not open the gate for any recognised write
        tool = str(event.get('tool_name') or '')
        gated = tool in EDIT_TOOLS + SHELLS + ('Skill',) or (tool.startswith('mcp__')
                                                            and bool(MCP_WRITE.search(tool.rsplit('__', 1)[-1])))
        log_event('phase_gate', tool, 'deny' if gated else 'allow', 'internal-error', error, started)
        if gated:
            return deny(f"workflow-axa: the phase gate failed ({type(error).__name__}: {error}), so it cannot check this "
                        "call. Report this to the workflow-axa owner; task records can still be written with record.py.")
        return 0


if __name__ == '__main__':
    sys.exit(main())
