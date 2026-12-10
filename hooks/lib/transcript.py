"""Reading a host transcript: what the owner typed (`user_text`, `queued_text`), their words compared (`clean`,
`bare`), stop and continue (`control_intent`), withdrawals and narrowings, and the incremental cached reading of the
JSONL file both hooks share (`cached_lines`).

Moved from phase_gate.py (audit 2026-12, A6); the reading rules are unchanged.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Iterator

from .paths import absolute, slash, under
from . import state as _state


PHASES = ('workflow-clarify', 'workflow-specify', 'workflow-execute', 'workflow-deliver')

TYPED = re.compile(r'<command-name>\s*/(?:workflow-axa:)?(workflow(?:-clarify|-specify|-execute|-deliver)?)\s*</command-name>'
                   r'|^\s*/(?:workflow-axa:)?(workflow(?:-clarify|-specify|-execute|-deliver)?)(?![\w-])', re.M)

# A task path may sit inside markdown emphasis (`**docs/plans/x**`, `_docs/plans/x_`): Putten, 2026-11-07.
TASK_PATH = re.compile(r'docs/plans/([A-Za-z0-9][\w.-]*?)(?=[*_]*(?:/|$|[\s"\'`),;]))')

TASK_NAMED = re.compile(r'docs/plans/([A-Za-z0-9][\w.-]*?)(?=[*_]*(?:/|$|[\s"\'`),;.]))|(?<![\w/-])(\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*)')

IDE_TEXT = re.compile(r'<(ide_\w+)>.*?</\1>', re.S)

SKILL_READ = re.compile(r'/(workflow(?:-clarify|-specify|-execute|-deliver)?)/SKILL\.md$')


def package_skill_read(data: dict[str, Any]) -> bool:
    """For plain_reply's Stop hook only (H2, 2026-11-11): a whole Read (no offset or limit) of the router's or a phase's
    SKILL.md, under CLAUDE_PLUGIN_ROOT when the host sets it. The gate's own activation below keeps its broader rule:
    any whole read of such a file turns the gate on (owner: "Preserve ALL existing ... protections")."""
    path = slash(str(data.get('file_path', '')))
    if data.get('limit') or data.get('offset') or not SKILL_READ.search(path):
        return False
    root = os.environ.get('CLAUDE_PLUGIN_ROOT')
    return not root or under(absolute(path, ''), absolute(root, ''))


def user_text(entry: dict[str, Any]) -> str | None:
    """What the user typed, or None for tool results, meta, sidechain (an agent's prompt), a subagent's hand-back or
    a task notification (origin other than human), hook or command output. IDE context tags are removed."""
    origin = entry.get('origin')
    if entry.get('type') != 'user' or entry.get('isMeta') or entry.get('isSidechain') or entry.get('isCompactSummary') \
            or 'toolUseResult' in entry or (isinstance(origin, dict) and origin.get('kind') != 'human'):
        return None
    message = entry.get('message') or {}
    if message.get('role', 'user') != 'user':
        return None
    content = message.get('content')
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        if any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in content):
            return None
        text = '\n'.join(str(b.get('text', '')) for b in content if isinstance(b, dict) and b.get('type') == 'text')
    else:
        return None
    return human_words(text)


DELEGATE_REPORT = re.compile(r'\A\s*Delegated task node:delegated-task:\S+ \(.*\)(?: in child thread \S+)? '
                             r'\[[^\]\n]+\]:')

HOST_NOTICE = re.compile(r'\A\s*(?:Context handoff \(|Note: the T3 server restarted,)')

AGENT_SENT = re.compile(r'\A\s*\[T3 Code: the agent in T3 thread "[^"\n]+" sent this message, not the user\.\]')

WRAPPED_MESSAGE = '\n\nUser message:\n'


def human_words(text: str) -> str | None:
    """The typed text without host notes and IDE context, or None for command output and notifications. T3 Code hands
    a finished delegate's result back as a plain user message with no origin field; only its opening line tells it
    from the owner, so the match is anchored at the start and an owner quoting one later in a message still speaks.
    T3's context handoffs and restart notes arrive the same way; only the message they deliver after
    "User message:" can be the owner's (workflow-paperclip, 2026-11-24)."""
    if re.search(r'<(?:local-command-std\w+|bash-std\w+|bash-input|user-prompt-submit-hook|task-notification)>', text):
        return None
    text = IDE_TEXT.sub(' ', re.sub(r'<system-reminder>.*?</system-reminder>', ' ', text, flags=re.S))
    if HOST_NOTICE.match(text):
        return human_words(text.split(WRAPPED_MESSAGE, 1)[1]) if WRAPPED_MESSAGE in text else None
    return None if DELEGATE_REPORT.match(text) or AGENT_SENT.match(text) else text


def queued_text(entry: dict[str, Any]) -> str | None:
    """A message the owner typed while the agent was working (Putten, 2026-11-07). The host records it as a
    `queued_command` attachment with a human origin; subagent hand-backs (origin peer), task notifications, sidechain
    and meta entries never count."""
    data = entry.get('attachment') or {}
    origin = data.get('origin')
    if data.get('type') != 'queued_command' or entry.get('isSidechain') or entry.get('isMeta') \
            or data.get('commandMode') != 'prompt' or not isinstance(origin, dict) or origin.get('kind') != 'human':
        return None
    prompt = data.get('prompt')
    if isinstance(prompt, str):
        text = prompt
    elif isinstance(prompt, list):
        text = '\n'.join(str(b.get('text', '')) for b in prompt if isinstance(b, dict) and b.get('type') == 'text')
    else:
        return None
    return human_words(text)


# Markdown bold or italic markers at word edges (`**x**`, `_x_`, `***x***`); markers inside a word (`my__task`) stay.
EMPHASIS = re.compile(r'(?<![\w*_])(?:\*\*\*|\*\*|__|\*|_)(?=\S)|(?<=\S)(?:\*\*\*|\*\*|__|\*|_)(?![\w*_])')


def bare(words: str) -> str:
    """Cleaned words without emphasis markers, for comparing a quote with the owner's message only (T1 of
    2026-11-12-gate-followups: the owner typed "**Approve r1, no report**"). Other checks of the owner's words
    (refusals, installs, commits, pauses) keep the plain cleaned text."""
    return re.sub(r'[\s.!?,;:]+$', '', EMPHASIS.sub('', words))


def clean(text: str) -> str:
    """Case, spacing, curly quotes and trailing punctuation ignored."""
    text = text.replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"')
    return re.sub(r'[\s.!?,;:]+$', '', ' '.join(text.split()).casefold())


# Approval forms that lift a plan-only pause. Deny by default: the first real clause is one explicit
# approval, and every later clause must be on the short allow list below. A hold word anywhere wins.
_COURTESY = re.compile(r"^(?:yes|yep|yeah|ja|ok|okay|sure|great|good|fine|perfect|thanks|thank you|lgtm|nice|please|yes please|"
                       r"looks good|looks great|all good|yes to all|alright|cool)$")

_ASK = re.compile(r"^(?:(?:yes|yep|yeah|ja|ok|okay|sure|great|good|fine|perfect|thanks|lgtm|alright|cool|please|i)[\s,]+)*"
                  r"(?:(?:approved?|aproved|approvd|goedgekeurd)(?: (?:plan )?r\d+)?|approve (?:it|this|the plan)|"
                  r"(?:implement|build)(?: (?:it|this|the plan|the approved plan|(?:plan )?r\d+))?|go ahead|go for it|go|proceed|"
                  r"do it|start implementing|ga je gang|doe maar|"
                  r"(?:continue|resume)(?: (?:this task|the task|the approved task|implementing|the build|with the build|"
                  r"(?:docs/plans/)?\d{4}-\d{2}-\d{2}-[\w-]+/?))?)"
                  r"(?: now)?(?: please)?(?: now)?(?: (?:implement|build|do) it(?: now)?(?: please)?)?"
                  r"(?:$|\s+(?:and|then)\s+(?P<rest>.+))")

_LIMIT = re.compile(r"^(?:but\s+)?(?:do not|don't|dont|never|no)\s+(?:commit|push|merge|deploy|publish|release|tag)\w*"
                    r"(?:\s+(?:or|and|nor)\s+(?:commit|push|merge|deploy|publish|release|tag)\w*)*"
                    r"(?:\s+(?:it|this|anything|yet|until i(?: have)? review\w*(?: it)?))?$")

_ALLOWED_TAIL = re.compile(
    r"^(?:(?:plan )?r\d+(?: as written)?|as written|"
    r"(?:implement|build) (?:it|this|the plan|(?:plan )?r\d+)(?: now)?(?: please)?|go ahead|go|go for it|do it|"
    r"(?:check|verify|test) (?:if|that|whether) it works?(?:ed)?(?: (?:let me know|tell me)(?: when (?:it'?s |you'?re |also )?done)?)?|"
    r"(?:let me know|tell me|report back)(?: when (?:it'?s |you'?re |also )?done)?|run the tests|thanks|thank you)$")

_HOLD = re.compile(r"\b(?:not|no|never|nope|don'?t|do not|wait\w*|hold|first|yet|until|later|tomorrow|next|once|"
                   r"before|after|pending|except|unless|conditional\w*|revise|discuss\w*|think|sleep|kidding|nvm|"
                   r"scratch|standby|tight|await\w*|minute|moment|monday|tuesday|wednesday|thursday|friday|"
                   r"saturday|sunday|sprint|reject\w*|instead|cancel\w*|undo|stop\w*|pause\w*|"
                   r"niet|nog|nee|wacht\w*|morgen|eerst|later|stoppen)\b")


def control_intent(text: str) -> str | None:
    """Recognise direct stop/resume requests, not feature prose mentioning a Stop button.

    This intentionally small vocabulary is not a natural-language permission classifier.
    Other wording remains subject to the phase instructions and host permissions.
    Pass the raw message where possible: a question mark means it is not an instruction.
    """
    words = clean(text)
    if re.search(r"\b(?:do not|don't|dont|never)\s+(?:ever\s+)?(?:start\s+)?(?:implementing|implement|building|build|"
                 r"write (?:application )?code|edit (?:application )?files)(?:\s+(?:it|this|anything|the plan|plan r\d+))?"
                 r"(?:[.!?;,]|$|\s+(?:yet|until|now|but|and)\b)", words):
        return 'pause'
    if re.match(r"^(?:please\s+)?(?:stop|pause|cancel)(?:[.!?]|$|\s+(?:now|here|this task|the task|working|coding|implementation)\b)", words):
        return 'pause'
    # "wait, not yet" after a go puts the pause back (sixth review).
    if re.match(r"^(?:please\s+)?(?:wait|hold on|hold up|hold off|not yet|no wait|nog niet|wacht)\b", words):
        return 'pause'
    # An explicit approval that asks for the build lifts a plan-only pause (rc.32; deny-by-default in
    # rc.33 after three independent reviews). Questions, held approvals and feature prose never do.
    if '?' in text:
        return None
    clauses = [c.strip() for c in re.split(r"[.;:!,\n]+|\s[-\u2013\u2014]+\s|\bbut\b", words) if c.strip()]
    clauses = [c for c in clauses if not _COURTESY.match(c)]
    if not clauses or any(_HOLD.search(c) for c in clauses if not _LIMIT.match(c)):
        return None
    first = next((c for c in clauses if not _LIMIT.match(c)), None)
    found = _ASK.match(first) if first else None
    if not found:
        return None
    tail = ([found.group('rest')] if found.group('rest') else []) + [c for c in clauses if c is not first]
    if all(_LIMIT.match(c) or _ALLOWED_TAIL.match(c) for c in tail):
        return 'resume'
    return None


# After an approval in an earlier session: words that withdraw it, and words that may narrow it (P1/P3 live tests).
REVOKED = re.compile(r"\b(?:revoke[sd]?|withdraw[sn]?|withdrawn|retract(?:ed|s)?)\b|\bnot approved\b|\bno longer approved\b"
                     r"|\bcancel (?:this|the) (?:task|approval|plan)\b|\bdo not (?:implement|continue)\b|\bdon't (?:implement|continue)\b")

RESTRICTS = re.compile(r"\b(?:but|except|only|without|nothing in|no changes? (?:to|in)|must not|never|leave)\b")


# The incremental reading both hooks share (A6): complete lines are folded into a state once and the state is cached,
# signed, with the byte offset it covers and digests of the file's first and last 4 KB before that offset. A cache that
# no longer matches the file (rewritten, truncated, another version of the hooks) is dropped and rebuilt.


def json_entries(text: str) -> Iterator[dict[str, Any]]:
    """The transcript's entries: each line that parses as a JSON object, in order."""
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            yield entry


def cached_lines(path: Path, cache: Path, version: str, valid: Callable[[Any], bool],
                 fresh: Callable[[], Any], fold: Callable[[bytes, Any], None]) -> tuple[Any, bytes]:
    """(state, tail): the cached state of `path` with every complete line folded in (`fold(chunk, state)`), written
    back when new lines were folded, and the bytes after the last newline (a line still being written), which the
    caller reads without caching. The state is a dict with at least `v`, `offset`, `head` and `mark`."""
    data = path.read_bytes()
    state = _state.read_cache(cache, valid)
    if state is None or state['v'] != version or not 0 <= state['offset'] <= len(data) \
            or (state['offset'] and data[state['offset'] - 1:state['offset']] != b'\n') \
            or state['head'] != _state.digest(data[:min(4096, state['offset'])]) \
            or state['mark'] != _state.digest(data[max(0, state['offset'] - 4096):state['offset']]):
        state = fresh()
    end = data.rfind(b'\n') + 1
    if end > state['offset']:
        fold(data[state['offset']:end], state)
        state.update(offset=end, head=_state.digest(data[:min(4096, end)]),
                     mark=_state.digest(data[max(0, end - 4096):end]))
        _state.write_cache(cache, state)
    return state, data[end:]
