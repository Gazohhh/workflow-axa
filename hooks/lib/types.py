"""The shapes the hooks pass around, typed (audit 2026-12, A3).

`Target` and `Fact` are NamedTuples, not dataclasses: they stay tuples, so the cached JSON form (a list), the old
unpacking `for kind, where, label in targets` and indexing `fact[1]` all keep working, while each field has a name and
a type. `Segment` is one simple command as lex/parse read it. The TypedDicts describe the JSON the hooks read (the
host's event, an offer file) and the cached scan state.
"""
from __future__ import annotations

from typing import Any, Literal, NamedTuple, Optional, TypedDict, Union

TargetKind = Literal["path", "git", "ambiguous", "unplaced", "refused", "mcp"]
FactKind = Literal["approve", "report", "shown", "other", "revoke", "restrict", "pause", "resume"]
Intent = Literal["pause", "resume"]


class Target(NamedTuple):
    """One place a tool call writes. kind: `path` (an absolute file or folder), `git` (a repository folder: a git
    operation), `ambiguous` (relative to a folder an unresolved variable named), `unplaced` (a write the checker can't
    place; `where` is the place it reaches or ''), `refused` (`label` is the refusal), `mcp` (an MCP write tool)."""
    kind: TargetKind
    where: str
    label: str


class Segment(NamedTuple):
    """One simple command: its words (program first; quotes removed), the files its output streams are redirected
    into, the files `<` reads, and whether a pipe feeds it."""
    words: list[str]
    redirects: list[str]
    inputs: list[str]
    piped: bool


class Fact(NamedTuple):
    """What one transcript says about one offer at one moment (approval.decide). `detail` is [turn, presentation] for
    an approval, else the words to quote. lo..hi bounds when it happened, in seconds (None: unbounded on that side)."""
    time: str
    kind: FactKind
    detail: Union[list[str], str]
    lo: Optional[float]
    hi: Optional[float]


class HookEvent(TypedDict, total=False):
    """The PreToolUse (or PostToolUse, UserPromptSubmit) JSON the host writes to the hook's stdin."""
    hook_event_name: str
    tool_name: str
    tool_input: dict[str, Any]
    cwd: str
    transcript_path: str
    session_id: str


class OfferCanonical(TypedDict, total=False):
    paths: list[str]
    operations: list[str]
    parent: Optional[int]
    parent_provenance: Optional[dict[str, Any]]


class Offer(TypedDict, total=False):
    """An offer file as skills/workflow/scripts/offers.py loads it (docs/plans/<task>/offers/offer-<id>.json)."""
    id: int
    task: str
    state: str
    created: str
    canonical: OfferCanonical
    decision: Optional[dict[str, Any]]
    presentation_format: int


class ScanCore(TypedDict):
    """The keys lib.session.fresh_state always sets."""
    v: str
    offset: int
    head: str
    mark: str
    n: int
    lines: int
    parsed: int
    active: bool
    rules: bool
    tasks: list[list[Any]]
    users: list[list[Any]]
    presented: dict[str, Any]
    asks: dict[str, Any]
    last_user: int
    last_words: str
    report_presented: dict[str, Any]
    chat_presented: dict[str, Any]
    paused_tasks: dict[str, Any]
    shown_at: dict[str, Any]
    shown_roots: dict[str, Any]
    chat_roots: dict[str, Any]
    user_tasks: dict[str, Any]
    fingerprints: dict[str, Any]
    replies: dict[str, Any]
    task_roots: dict[str, Any]
    small_shown: dict[str, Any]


class ScanState(ScanCore, total=False):
    """lib.session.scan's cached state of one transcript: fresh_state's keys, plus the two feed may add."""
    intents: dict[str, Any]
    lifted: dict[str, Any]
