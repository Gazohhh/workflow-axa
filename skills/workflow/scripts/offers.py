"""Offers: the one approval record of the redesign (REDESIGN.md §3.4, contracts C-OFFER-1, -6). Run as `record.py offer`.

An offer is what the agent proposes to change, under an id that never changes. Its **canonical fields** authorise:
behaviour, paths, operations, delegable paths and operations (what a child may receive), exclusions, conditions,
required checks, optional requirements by stable R-id and worker_cap (1 or 2), and, for a child, its parent
offer and the parent's approval provenance; `lightweight: true` (stored
only when true, so older hashes stay valid) makes it the short two-answer offer. Changing any canonical field
means a new offer that supersedes the old one; the display text can change freely.

Stored as `<task folder>/offers/offer-<id>.json`. `state` is a cache, never proof: `draft` (written; it becomes
pending only when the hook sees a verified presentation), `approved` (with its decision reference, which the hook
re-validates against the transcript whenever it relies on it), `superseded` or `revoked`.

usage (via record.py):
  record.py offer create    <task-folder> <offer.json | ->     new draft offer; prints its id and hash
  record.py offer revise    <task-folder> <id> <offer.json | -> new offer replacing <id>, which becomes superseded
  record.py offer extend    <task-folder> <id> <additions.json | ->   new offer: <id> plus added list entries and
                                                              one sentence of added behaviour ({"behaviour": ...,
                                                              "paths": [...], ...}); <id> becomes superseded
  record.py offer derive    <task-folder> <parent-id> <child.json | ->   child offer, checked against the parent
  record.py offer present   <task-folder> <id> [--root PROJECT] [--question] [--full]   print the presentation to show the owner
  record.py offer presentation <task-folder> <id> asked|html-first|chat   the owner's choice of the one question
  record.py offer approve   <task-folder> <id> --session S --turn T --presentation P   record the decision reference
  record.py offer revoke    <task-folder> <id>
  record.py offer show      <task-folder> <id>
  record.py offer list      <task-folder>
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import pathlib
import re
import sys
import unicodedata

LISTS = ("paths", "operations", "delegable_paths", "delegable_operations", "exclusions", "conditions", "checks")
CANONICAL = ("behaviour",) + LISTS + ("parent", "parent_provenance")
BATCH_FIELDS = ("requirements", "worker_cap")
REQUIREMENT_ID = re.compile(r"R[1-9][0-9]*(?:\.[1-9][0-9]*)*")
STATES = ("draft", "approved", "superseded", "revoked")
# C-OFFER-1 names the stored `draft` state "pending": a draft is pending once the hook sees a verified presentation,
# which is never stored. Only these documented names may differ from STATES.
STATE_ALIASES = {"pending": "draft"}
# The offer lifecycle: event -> (states it may happen in, the state after it, None for unchanged, and the refusal).
# Every state change goes through transition(); nothing leaves superseded or revoked.
TRANSITIONS = {
    "approve": (("draft",), "approved", "offer #{id} is {state}; only a draft offer can be approved"),
    "reapprove": (("approved",), "approved", "offer #{id} is {state}; only an approved offer can be approved again"),
    "supersede": (("draft", "approved"), "superseded", "offer #{id} is {state}; revise the current offer"),
    "revoke": (("draft", "approved"), "revoked", "offer #{id} is already {state}"),
    "decide_presentation": (("draft", "approved"), None, "offer #{id} is {state}"),
}
INITIAL_STATE = "draft"  # what `offer create`, `revise`, `extend` and `derive` write
REQUIRED = {"id": int, "canonical": dict, "hash": str, "state": str}
DECISIONS = ("asked", "html-first", "chat")
OFFER_FILE = re.compile(r"^offer-(\d+)\.json$")


class OfferError(ValueError):
    """A refusal; nothing was written."""


def _record():
    """record.py next to this file: its lock and atomic write keep offers as safe as the other records."""
    name = "workflow_axa_record"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, pathlib.Path(__file__).with_name("record.py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def _root_relative(entry: str) -> bool:
    parts = entry.rstrip("/").split("/")
    return bool(entry) and entry == entry.strip() and "\\" not in entry and not entry.startswith(("/", "~")) \
        and not re.match(r"^[A-Za-z]:", entry) and all(part not in ("", ".", "..") for part in parts)


CODE_FIRST = re.compile(r"^\s*(C(?:-[A-Z]+)+-\d+|[A-Z]{1,3}\d+(?:[.-]\d+)?"
                        r"|(?i:offer|agreement|ticket|revision)\s+#?\d+)\b")
RECORD_CODE_FIRST = re.compile(r"^\s*(C(?:-[A-Z]+)+-\d+|(?i:offer|agreement|ticket|revision)\s+#?\d+"
                               r"|[A-Z]{1,2}\d+(?=:|,|-[A-Z]{1,2}\d))")


def id_first(text: str) -> str | None:
    """The code a question or text starts with (O1, T6, S2, C-OFFER-8, "Agreement 7", "Offer #2"), or None when it
    starts with words. The owner reads the meaning first; a code may follow it as a reference."""
    found = CODE_FIRST.match(text)
    return found.group(1) if found else None


def record_code_first(text: str) -> str | None:
    """The narrower test an offer's behaviour must pass: only an unmistakable record code at the start ("Offer #2",
    "Agreement 7", C-OFFER-8, "T1:", "R41-R44"), so a product name such as S3 or H1 never blocks an offer."""
    found = RECORD_CODE_FIRST.match(text)
    return found.group(1) if found else None


def worker_cap(canonical: dict) -> int:
    """Zero means no automatic dispatch. A cap never grants work outside the explicit delegation."""
    cap = canonical.get("worker_cap")
    if (type(cap) is not int or cap not in (1, 2) or canonical.get("lightweight")
            or canonical.get("parent") is not None or canonical.get("parent_provenance") is not None):
        return 0
    delegated = canonical.get("delegable_paths", [])
    operations = canonical.get("delegable_operations", [])
    if not (delegated or operations):
        return 0
    if any(not any(_covers(scope, path) for scope in canonical.get("paths", [])) for path in delegated):
        return 0
    if any(op not in canonical.get("operations", []) for op in operations):
        return 0
    return cap


def canonical_fields(data: dict) -> dict:
    """The canonical part of an input, validated: behaviour is text, the lists are lists of text, paths are
    root-relative (a folder ends with `/`, `*` and `**` are globs)."""
    if not isinstance(data, dict):
        raise OfferError("an offer is a JSON object")
    unknown = set(data) - set(CANONICAL + BATCH_FIELDS) - {"display", "lightweight"}
    if unknown:
        raise OfferError(f"unknown offer fields: {', '.join(sorted(unknown))}")
    behaviour = data.get("behaviour")
    if not isinstance(behaviour, str) or not behaviour.strip():
        raise OfferError("behaviour must say, in words, what changes")
    code = record_code_first(behaviour)
    if code:
        raise OfferError(f"behaviour starts with the code \"{code}\": put the meaning first and the code after it, "
                         "as a reference (meaning first)")
    out = {"behaviour": behaviour.strip()}
    for key in LISTS:
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            raise OfferError(f"{key} must be a list of text")
        out[key] = sorted(dict.fromkeys(v.strip() for v in value))
    for key in ("paths", "delegable_paths"):
        bad = [p for p in out[key] if not _root_relative(p)]
        if bad:
            raise OfferError(f"{key} must be root-relative: {', '.join(bad)}")
    if not out["paths"] and not out["operations"]:
        raise OfferError("an offer names the paths or operations it allows")
    out["parent"] = data.get("parent")
    out["parent_provenance"] = data.get("parent_provenance")
    lightweight = data.get("lightweight", False)
    if not isinstance(lightweight, bool):
        raise OfferError("lightweight must be true or false")
    if lightweight:
        out["lightweight"] = True
    if "requirements" in data:
        items = data["requirements"]
        if not isinstance(items, dict) or not items or not all(
            isinstance(key, str) and REQUIREMENT_ID.fullmatch(key) and isinstance(value, str) and value.strip()
            for key, value in items.items()
        ):
            raise OfferError("requirements must map distinct IDs such as R1 and R2.1 to nonempty text")
        out["requirements"] = {key: items[key] for key in sorted(items)}
    if "worker_cap" in data:
        out["worker_cap"] = data["worker_cap"]
        if not worker_cap(out):
            raise OfferError("worker_cap requires 1 or 2 on a non-lightweight root offer with bounded delegation")
    return out


def offer_hash(canonical: dict) -> str:
    """SHA-256 of the canonical fields only (sorted JSON): display text, state and the CSS line never change it."""
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def folder_of(task: str) -> pathlib.Path:
    folder = pathlib.Path(task)
    if not folder.is_dir():
        raise OfferError(f"task folder {folder} does not exist")
    return folder


def offer_path(folder: pathlib.Path, offer_id: int) -> pathlib.Path:
    return folder / "offers" / f"offer-{offer_id}.json"


def next_state(state: str, event: str) -> str:
    """The state after `event` in `state`, from TRANSITIONS; OfferError when the event isn't allowed there."""
    if event not in TRANSITIONS:
        raise ValueError(f"unknown offer event {event!r}; one of {', '.join(TRANSITIONS)}")
    if state not in STATES:
        raise ValueError(f"unknown offer state {state!r}; one of {', '.join(STATES)}")
    allowed, after, _ = TRANSITIONS[event]
    if state not in allowed:
        raise OfferError(f"offer event {event} is not allowed in state {state}")
    return state if after is None else after


def check_transition(offer: dict, event: str) -> None:
    """Refuse `event` on this offer, with the event's own message, when TRANSITIONS doesn't allow it."""
    try:
        next_state(offer["state"], event)
    except OfferError:
        raise OfferError(TRANSITIONS[event][2].format(id=offer["id"], state=offer["state"])) from None


def transition(offer: dict, event: str, **changes) -> dict:
    """The one place an offer's state changes: check `event` against TRANSITIONS, then set the new state and the
    event's other fields (`changes`). The caller holds task_lock and saves the offer."""
    check_transition(offer, event)
    offer.update(changes, state=next_state(offer["state"], event))
    return offer


def checked_record(offer, offer_id: int) -> dict:
    """A loaded record's required fields and state, before anything relies on them."""
    if not isinstance(offer, dict):
        raise OfferError(f"offer #{offer_id} is not a JSON object")
    for key, kind in REQUIRED.items():
        if not isinstance(offer.get(key), kind) or (kind is int and isinstance(offer.get(key), bool)):
            raise OfferError(f"offer #{offer_id} has no valid {key} field")
    if offer["id"] != offer_id:
        raise OfferError(f"offer #{offer_id} is stored as offer #{offer['id']}")
    if offer["state"] not in STATES:
        raise OfferError(f"offer #{offer_id} has the unknown state {offer['state']!r}; one of {', '.join(STATES)}")
    if offer.get("decision") is not None and not isinstance(offer["decision"], dict):
        raise OfferError(f"offer #{offer_id} has a decision reference that is not a JSON object")
    return offer


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise OfferError(f"duplicate JSON field {key!r}")
        fields[key] = value
    return fields


def load(folder: pathlib.Path, offer_id: int) -> dict:
    try:
        offer = json.loads(offer_path(folder, offer_id).read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    except FileNotFoundError:
        raise OfferError(f"offer #{offer_id} does not exist in {folder}") from None
    except ValueError as exc:
        raise OfferError(f"offer #{offer_id} is not valid JSON ({exc})") from None
    offer = checked_record(offer, offer_id)
    if offer_hash(offer.get("canonical", {})) != offer.get("hash"):
        raise OfferError(f"offer #{offer_id} was edited by hand: its canonical fields no longer match its hash")
    c = offer["canonical"]
    if any(key in c for key in BATCH_FIELDS):
        if offer.get("presentation_format") not in (5, 6) or canonical_fields(c) != c:
            raise OfferError(f"offer #{offer_id} has invalid batch fields or an incompatible presentation")
    return offer


def all_offers(folder: pathlib.Path) -> list[dict]:
    found = []
    for path in sorted((folder / "offers").glob("offer-*.json")) if (folder / "offers").is_dir() else []:
        if OFFER_FILE.match(path.name):
            found.append(load(folder, int(OFFER_FILE.match(path.name)[1])))
    return sorted(found, key=lambda o: o["id"])


def task_lock(folder: pathlib.Path):
    """One lock per task's offers, held around every read-validate-write, so two transitions never interleave (a
    stale approval can't overwrite a revocation, two creates can't take the same id)."""
    (folder / "offers").mkdir(exist_ok=True)
    return _record().locked(folder / "offers" / "offers")


def save(folder: pathlib.Path, offer: dict, new: bool) -> None:
    """Write one offer; callers hold task_lock and loaded the offer inside it."""
    path = offer_path(folder, offer["id"])
    data = (json.dumps(offer, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    record = _record()
    if new:
        record.write_safely(path, data)
    else:
        record.write_safely(path, data, hashlib.sha256(path.read_bytes()).hexdigest())


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def new_offer(folder: pathlib.Path, canonical: dict, display: str, supersedes: int | None = None,
              presentation_format: int = 5) -> dict:
    ids = [o["id"] for o in all_offers(folder)]
    offer = {"schema": 1, "presentation_format": presentation_format, "id": (max(ids) + 1) if ids else 1,
             "task": folder.resolve().name, "created": now(),
             "canonical": canonical, "hash": offer_hash(canonical), "display": display, "state": INITIAL_STATE,
             "presentation_decision": None, "decision": None, "supersedes": supersedes, "superseded_by": None}
    save(folder, offer, new=True)
    return offer


def create(folder: pathlib.Path, data: dict) -> dict:
    if data.get("parent") is not None or data.get("parent_provenance") is not None:
        raise OfferError("a child offer is made with `offer derive`, which checks it against its parent")
    canonical = canonical_fields(data)
    with task_lock(folder):
        return new_offer(folder, canonical, str(data.get("display", "")))


def kept_delegation(old: dict, data: dict, notes: list[str]) -> dict:
    """A revision that leaves out a delegable key keeps the earlier offer's entries its own paths or operations still
    cover; an explicit list, even an empty one, is taken as written."""
    out = dict(data)
    paths = [p for p in data.get("paths", []) if isinstance(p, str)]
    operations = [o for o in data.get("operations", []) if isinstance(o, str)]
    for key, still in (("delegable_paths", lambda d: any(_covers(p.strip(), d) for p in paths)),
                       ("delegable_operations", lambda d: d in (o.strip() for o in operations))):
        if key in data or not old["canonical"][key]:
            continue
        out[key] = [entry for entry in old["canonical"][key] if still(entry)]
        if out[key]:
            notes.append(f"kept the {key.replace('_', ' ')} of offer #{old['id']}: {', '.join(out[key])} "
                         f"(give \"{key}\": [] to drop them)")
    return out


def revise(folder: pathlib.Path, old_id: int, data: dict, notes: list[str] | None = None) -> dict:
    with task_lock(folder):
        return _revise(folder, load(folder, old_id), data, [] if notes is None else notes)


def extend(folder: pathlib.Path, old_id: int, additions: dict, notes: list[str] | None = None) -> dict:
    """A revision that adds list entries and one sentence of behaviour to the current offer; the rest stays as it is.
    Added paths are delegable too when the offer delegated all of its paths."""
    if not isinstance(additions, dict):
        raise OfferError("the additions are a JSON object")
    unknown = set(additions) - set(LISTS) - {"behaviour"}
    if unknown:
        raise OfferError(f"unknown addition fields: {', '.join(sorted(unknown))} (extend adds "
                         f"behaviour and {', '.join(LISTS)})")
    behaviour = additions.get("behaviour")
    if not isinstance(behaviour, str) or not behaviour.strip():
        raise OfferError("behaviour must say, in words, what the extension adds")
    with task_lock(folder):
        old = load(folder, old_id)
        c = old["canonical"]
        data = {"behaviour": f"{c['behaviour']} Added: {behaviour.strip()}",
                **{key: c[key] for key in BATCH_FIELDS if key in c},
                **({"lightweight": True} if c.get("lightweight") else {})}
        for key in LISTS:
            added = additions.get(key, [])
            if not isinstance(added, list) or not all(isinstance(v, str) and v.strip() for v in added):
                raise OfferError(f"{key} must be a list of text")
            data[key] = c[key] + [v.strip() for v in added if v.strip() not in c[key]]
        if c["delegable_paths"] and c["delegable_paths"] == c["paths"]:
            data["delegable_paths"] = list(data["paths"])
        if all(data[key] == c[key] for key in LISTS):
            raise OfferError(f"the additions add nothing to offer #{old_id}: every entry is already in it")
        return _revise(folder, old, data, [] if notes is None else notes)


def _unmatched_requirements(before: dict, after: dict) -> bool:
    previous, current = before.get("requirements", {}), after.get("requirements", {})
    return bool(previous or current) and previous.keys().isdisjoint(current)


def _revise(folder: pathlib.Path, old: dict, data: dict, notes: list[str]) -> dict:
    """The new offer replacing `old`; callers hold task_lock and loaded `old` inside it."""
    old_id = old["id"]
    check_transition(old, "supersede")
    parent_id = old["canonical"]["parent"]
    data = kept_delegation(old, data, notes)
    canonical = canonical_fields({**data, "parent": None, "parent_provenance": None})
    if parent_id is not None:  # a child's revision gets exactly the checks and inheritance of derive
        canonical = child_canonical(load(folder, parent_id), canonical)
    if offer_hash(canonical) == old["hash"]:
        raise OfferError(f"the canonical fields are unchanged; offer #{old_id} still stands (edit display text only)")
    compact = parent_id is None and old["state"] == "approved" and old.get("decision")
    if _unmatched_requirements(old["canonical"], canonical):
        compact = False
    offer = new_offer(folder, canonical, str(data.get("display", "")), supersedes=old_id,
                      presentation_format=6 if compact else 5)
    transition(old, "supersede", superseded_by=offer["id"])
    save(folder, old, new=False)
    return offer


def _segment(pattern: str, name: str) -> bool:
    """One folder or file name against one glob segment: `*` (and a `**` inside a name) and `?` stay in the name."""
    regex = re.escape(pattern).replace(r"\*\*", r"\*").replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
    return re.fullmatch(regex, name) is not None


def _glob(parts: list[str], names: list[str]) -> bool:
    """G1: segment globs. A whole `**` segment matches any number of folders, none included (`src/**/a.ts` covers
    src/a.ts, the usual globstar); a trailing `**` needs at least one name below, so `src/**` never covers the folder
    `src` itself (narrower than globstar, on purpose: fails closed for a write to the folder; list `src/` for that)."""
    if not parts:
        return not names
    if parts[0] == "**":
        if len(parts) == 1:
            return bool(names)
        return any(_glob(parts[1:], names[i:]) for i in range(len(names) + 1))
    return bool(names) and _segment(parts[0], names[0]) and _glob(parts[1:], names[1:])


def _covers(scope: str, entry: str) -> bool:
    """Whether one delegable path entry covers a child entry: the same path, a folder (`dir/`) containing it, or a
    glob matching it (`_glob`: `*` and `?` stay inside one name, only a whole `**` segment crosses folders). A child
    glob or folder must sit inside a parent folder or be the same text."""
    if scope == entry:
        return True
    if scope.endswith("/"):
        return entry.startswith(scope) or entry == scope.rstrip("/")
    if "*" in scope or "?" in scope:
        if "*" in entry or "?" in entry or entry.endswith("/"):
            return False
        return _glob(scope.split("/"), entry.split("/"))
    return False


def subset_problem(parent: dict, child: dict) -> str | None:
    """C-OFFER-6: why the child's paths and operations are not inside what the parent lists as delegable, or why
    the child would pass on more than it received itself."""
    canon = parent["canonical"]
    if "worker_cap" in child:
        return "a child may not allocate a worker cap"
    if any(canon.get("requirements", {}).get(k) != v for k, v in child.get("requirements", {}).items()):
        return "the child's requirements must come from the parent unchanged"
    paths = [p for p in child["paths"] if not any(_covers(s, p) for s in canon["delegable_paths"])]
    if paths:
        return f"paths outside the parent's delegable paths: {', '.join(paths)}"
    operations = [o for o in child["operations"] if o not in canon["delegable_operations"]]
    if operations:
        return f"operations the parent does not delegate: {', '.join(operations)}"
    bad = [p for p in child["delegable_paths"] if not any(_covers(s, p) for s in child["paths"])]
    bad += [o for o in child["delegable_operations"] if o not in child["operations"]]
    if bad:
        return f"the child would delegate more than it received: {', '.join(bad)}"
    return None


def child_canonical(parent: dict, child: dict) -> dict:
    """The child's canonical fields after the checks: inside the parent's delegable scope, with the parent's
    exclusions, conditions and checks inherited (a child may only add), and the parent's approval provenance."""
    if parent["state"] != "approved" or not parent.get("decision"):
        raise OfferError(f"offer #{parent['id']} is not approved; a child can only derive from an approved offer")
    problem = subset_problem(parent, child)
    if problem:
        raise OfferError(f"the child offer is not a subset of offer #{parent['id']}: {problem}")
    canon = parent["canonical"]
    child = dict(child)
    for key in ("exclusions", "conditions", "checks"):
        child[key] = sorted(set(child[key]) | set(canon[key]))
    child["parent"] = parent["id"]
    child["parent_provenance"] = parent["decision"]
    return child


def derive(folder: pathlib.Path, parent_id: int, data: dict) -> dict:
    child = canonical_fields({**data, "parent": None, "parent_provenance": None})
    with task_lock(folder):
        canonical = child_canonical(load(folder, parent_id), child)
        return new_offer(folder, canonical, str(data.get("display", "")))


def workspace_of(folder: pathlib.Path) -> str:
    """The project root a task folder belongs to (<root>/docs/plans/<task>), as a forward-slash path."""
    return folder.resolve().parents[2].as_posix() if len(folder.resolve().parents) > 2 else folder.resolve().as_posix()


def rendering(offer: dict, folder: pathlib.Path | None = None) -> str:
    """Format 1, frozen: the hook still accepts it for offers shown before format 2 (presentation). Every canonical field, in a fixed order, with the hash, the task and
    the workspace (so identical offers in two tasks or two checkouts are different presentations). Each value is
    JSON-encoded, so supplied text (a newline, a field label, the delimiter) can never pose as another field or end
    the block. The hook compares a shown block byte for byte with this text."""
    c = offer["canonical"]
    value = lambda v: json.dumps(v, ensure_ascii=False)
    where = f" · task {offer['task']} · {workspace_of(folder)}" if folder is not None else f" · task {offer['task']}"
    lines = [f"--- workflow-axa offer #{offer['id']} ({offer['hash']}){where} ---",
             f"Behaviour: {value(c['behaviour'])}",
             f"Paths: {value(c['paths'])}",
             f"Operations: {value(c['operations'])}",
             f"Delegable paths: {value(c['delegable_paths'])}",
             f"Delegable operations: {value(c['delegable_operations'])}",
             f"Excludes: {value(c['exclusions'])}",
             f"Conditions: {value(c['conditions'])}",
             f"Checks: {value(c['checks'])}",
             f"Parent: {value(c['parent'])}",
             f"Parent provenance: {value(c['parent_provenance'])}",
             f"--- end offer #{offer['id']} ---"]
    return "\n".join(lines)


MARKDOWN_SPECIAL = set("\\`*_[]<>&|~")
LINK_LIKE = re.compile(r"://|www\.|@", re.IGNORECASE)
ANSWER_LINE = ("Reply **approve** to approve from this summary, **show report** to see review.html first, or tell me "
               "what to change. (`/approve {id}`, `/report {id}`, yes, ok, go, ja, akkoord and doe maar work too.)")
QUESTION_LINE = "How would you like to proceed: Show review.html first, Approve from this summary, or Change something?"
LIGHT_QUESTION_LINE = "Approve or Change something?"


def _visible(value: str) -> str:
    """One line in which every control, format or separator character, and every backslash, is spelled out, so nothing
    in a value can break the line, hide text or pose as an escape the renderer made."""
    out = []
    for ch in value:
        if ch == "\\":
            out.append("\\\\")
        elif ch in "\n\r\t":
            out.append({"\n": "\\n", "\r": "\\r", "\t": "\\t"}[ch])
        elif unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Zl", "Zp"):
            out.append(f"\\u{ord(ch):04x}" if ord(ch) <= 0xFFFF else f"\\U{ord(ch):08x}")
        else:
            out.append(ch)
    return "".join(out)


def _code(value: str) -> str:
    """A code span that shows `value` literally, whatever backticks it contains (CommonMark code spans)."""
    text = _visible(value)
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if text[:1] in ("`", " ") or text[-1:] in ("`", " ") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def _prose(value: str) -> str:
    """Plain text that renders as itself: Markdown punctuation escaped, a link-like value shown as code instead."""
    text = _visible(value)
    if LINK_LIKE.search(text):
        return _code(value)
    escaped = "".join("\\" + ch if ch in MARKDOWN_SPECIAL else ch for ch in text)
    if escaped[:1] in ("#", "+", "-", "="):
        return "\\" + escaped
    return re.sub(r"^(\d+)([.)])", r"\1\\\2", escaped)


def _prose_words(value: str) -> str:
    """Format 4 prose: like `_prose`, but only the words that look like a link or an address are shown as code, so
    one address no longer turns the whole text into a code block and still never becomes a clickable link."""
    if not LINK_LIKE.search(value):
        return _prose(value)
    out = []
    for part in re.split(r"(\s+)", value):
        if not part or part.isspace():
            out.append(_visible(part))
        elif LINK_LIKE.search(part):
            out.append(_code(part))
        else:
            out.append("".join("\\" + ch if ch in MARKDOWN_SPECIAL else ch for ch in _visible(part)))
    text = "".join(out)
    if text[:1] in ("#", "+", "-", "="):
        return "\\" + text
    return re.sub(r"^(\d+)([.)])", r"\1\\\2", text)


def revision_base(offer: dict, folder: pathlib.Path | None) -> dict | None:
    """Return a linked predecessor for display. Only the hook can verify its decision against the transcript."""
    previous = offer.get("supersedes")
    if folder is None or offer.get("presentation_format") != 6:
        return None
    if not isinstance(previous, int) or isinstance(previous, bool) or not 0 < previous < offer["id"]:
        return None
    try:
        base = load(folder, previous)
        if (base["state"] != "superseded" or base.get("superseded_by") != offer["id"]
                or not base.get("task") == offer["task"] == folder.resolve().name):
            return None
        decision = base.get("decision") or {}
        for key in ("session", "turn", "presentation"):
            if not isinstance(decision.get(key), str) or not decision[key].strip():
                return None
        for item in (base, offer):
            c = item["canonical"]
            if c.get("parent") is not None or c.get("parent_provenance") is not None or canonical_fields(c) != c:
                return None
        if _unmatched_requirements(base["canonical"], offer["canonical"]):
            return None
        return base
    except (OfferError, OSError):
        return None


def presentation(offer: dict, folder: pathlib.Path | None = None, question: bool = False) -> str:
    """Formats 2 and 3: the offer as a readable message (format 3 opens with "What you are asked to approve" and keeps
    the id in the footer), generated so the agent only copies it. Every canonical field is shown
    (empty lists as "None."; delegation and parent sections only when set), values escaped so they render as written,
    then the one question, the answer forms (not in the question tool's variant) and a footer that names the offer,
    its hash, its task and its workspace. The hook compares it exactly; `rendering()` stays the frozen format 1.
    A lightweight offer is the short form: empty protected actions, exclusions and conditions are left out, and its
    question is "Approve or Change something?" with no answer line. Format 5 opens a revision with what changed since
    the offer it superseded (read from that offer's hash-checked record) and shows delegable files equal to the
    allowed files as "All allowed files.". Format 6 binds a compact revision to the previous decision."""
    c = offer["canonical"]
    prose = _prose_words if offer.get("presentation_format", 1) >= 4 else _prose
    light = c.get("lightweight") is True

    def section(title: str, items: list[str], always: bool = True) -> list[str]:
        if not items and not always:
            return []
        return [f"### {title}", ""] + ([f"- {item}" for item in items] or ["- None."]) + [""]

    fmt = offer.get("presentation_format", 1)
    title = f"## Offer #{offer['id']}" if fmt in (1, 2) else "## What you are asked to approve"
    lines = [title, ""]
    base = revision_base(offer, folder)
    if base:
        lines += section(f"Changed since offer #{base['id']}", differences(base["canonical"], c, prose, compact=True))
        path = f"docs/plans/{offer['task']}/offers/offer-{offer['id']}.json"
        lines += [f"Everything else stays as agreed. Full scope: {_code(path)}",
                  "", _code(f"Base {base['hash']} · decision {offer_hash(base['decision'])}"), ""]
    else:
        if fmt == 6 and any(key in c for key in BATCH_FIELDS):
            lines += ["The previous decision could not be verified. Review the full scope below.", ""]
        if fmt == 5 and offer.get("supersedes") is not None and folder is not None:
            lines += section(f"Changed since offer #{offer['supersedes']}", changes(offer, folder, prose), False)
        lines += section("What will change", [prose(c["behaviour"])])
        if "requirements" in c:
            lines += section("Requirements", [f"{key}: {prose(c['requirements'][key])}"
                                             for key in sorted(c["requirements"])])
        if "worker_cap" in c:
            lines += [f"- Worker cap: {c['worker_cap']}", ""]
        lines += section("Files allowed to change", [_code(p) for p in c["paths"]])
        lines += section("Protected actions", [_code(o) for o in c["operations"]], not light)
        if c["delegable_paths"]:
            every = fmt >= 5 and c["delegable_paths"] == c["paths"]
            lines += section("Delegable files", ["All allowed files."] if every else [_code(p) for p in c["delegable_paths"]])
        if c["delegable_operations"]:
            lines += section("Delegable protected actions", [_code(o) for o in c["delegable_operations"]])
        lines += section("Excluded", [prose(e) for e in c["exclusions"]], not light)
        lines += section("Conditions", [prose(e) for e in c["conditions"]], not light)
        lines += section("Required checks", [prose(e) for e in c["checks"]])
        for key, title in (("parent", "Parent offer"), ("parent_provenance", "Parent approval provenance")):
            if c[key] is not None:
                lines += section(title, [_code(json.dumps(c[key], ensure_ascii=False, sort_keys=True, separators=(",", ":")))])
    lines += [LIGHT_QUESTION_LINE if light else QUESTION_LINE, ""]
    if not question and not light:
        lines += [ANSWER_LINE.format(id=offer["id"]), ""]
    where = f" · {workspace_of(folder)}" if folder is not None else ""
    lines.append(_code(f"Offer #{offer['id']} · {offer['hash']} · task {offer['task']}{where}"))
    return "\n".join(lines)


CHANGE_LABELS = (("paths", "Files allowed to change", True), ("operations", "Protected actions", True),
                 ("delegable_paths", "Delegable files", True), ("delegable_operations", "Delegable protected actions", True),
                 ("exclusions", "Excluded", False), ("conditions", "Conditions", False), ("checks", "Required checks", False))


def changes(offer: dict, folder: pathlib.Path, prose) -> list[str]:
    """Format 5: what differs from the offer this one superseded, read from that offer's hash-checked record."""
    try:
        before = load(folder, offer["supersedes"])["canonical"]
    except OfferError:
        return [f"Offer #{offer['supersedes']} can't be read, so compare the whole offer below."]
    return differences(before, offer["canonical"], prose, compact=False)


def differences(before: dict, now: dict, prose, compact: bool) -> list[str]:
    out = []
    previous, current = before.get("requirements", {}), now.get("requirements", {})
    if _unmatched_requirements(before, now):
        out.append("No shared requirement IDs. Review the full scope below.")
    for key in sorted(previous.keys() | current.keys()):
        if key not in current:
            out.append(f"{key} removed: {prose(previous[key])}")
        elif key not in previous:
            out.append(f"{key} added" + (f": {prose(current[key])}" if compact else ""))
        elif previous[key] != current[key]:
            out.append(f"{key} before: {prose(previous[key])}")
            if compact:
                out.append(f"{key} after: {prose(current[key])}")
    if before.get("worker_cap") != now.get("worker_cap"):
        out.append(f"Worker cap: {before.get('worker_cap', 'off')} → {now.get('worker_cap', 'off')}")
    if before["behaviour"] != now["behaviour"]:
        prefix = before["behaviour"] + " Added: "
        if not compact:
            out.append("What will change: reworded")
        elif now["behaviour"].startswith(prefix):
            out.append("Additional work: " + prose(now["behaviour"][len(prefix):]))
        else:
            out.append("Replacement scope: " + prose(now["behaviour"]))
    if compact and before.get("lightweight") != now.get("lightweight"):
        out.append("Lightweight edit: " + ("yes" if now.get("lightweight") else "no"))
    for key, label, code in CHANGE_LABELS:
        show = _code if code else prose
        for word, values in (("added", [v for v in now[key] if v not in before[key]]),
                             ("removed", [v for v in before[key] if v not in now[key]])):
            if values:
                out.append(f"{label}, {word}: " + "; ".join(show(v) for v in values))
    return out


def css_line(root: pathlib.Path | None) -> str:
    """Display only, outside the rendering and its hash (C-OFFER-2): switching CSS never invalidates an offer."""
    spec = importlib.util.spec_from_file_location("workflow_axa_settings", pathlib.Path(__file__).with_name("settings.py"))
    settings = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(settings)
    allowed = settings.css_allowed(root)
    return f"CSS: {'on' if allowed else 'off'} (machine setting{', project says never' if root and settings.project_never(root) else ''}; display only)"


def set_presentation(folder: pathlib.Path, offer_id: int, decision: str) -> dict:
    if decision not in DECISIONS:
        raise OfferError(f"the presentation decision is one of {', '.join(DECISIONS)}")
    with task_lock(folder):
        offer = load(folder, offer_id)
        transition(offer, "decide_presentation", presentation_decision=decision)
        save(folder, offer, new=False)
        return offer


def approve(folder: pathlib.Path, offer_id: int, session: str, turn: str, presentation: str | None) -> dict:
    """Record the decision reference: host session id, the user turn id of the answer and the presentation it
    answered. It is a cache: the hook re-validates it against the host transcript before relying on it."""
    if not session.strip() or not turn.strip() or not (presentation or "").strip():
        raise OfferError("the decision reference needs the session id, the user turn id and the presentation reference")
    with task_lock(folder):
        offer = load(folder, offer_id)
        transition(offer, "approve", decision={"session": session.strip(), "turn": turn.strip(),
                                               "presentation": presentation.strip(), "recorded": now()})
        save(folder, offer, new=False)
        return offer


def reapprove(folder: pathlib.Path, offer_id: int, session: str, turn: str, presentation: str) -> dict:
    """A fresh approval of an already approved offer (after a withdrawal and a new presentation) replaces its decision
    reference. Children derived from the old one stop validating (their parent provenance no longer matches)."""
    if not session.strip() or not turn.strip() or not (presentation or "").strip():
        raise OfferError("the decision reference needs the session id, the user turn id and the presentation reference")
    with task_lock(folder):
        offer = load(folder, offer_id)
        transition(offer, "reapprove", decision={"session": session.strip(), "turn": turn.strip(),
                                                 "presentation": presentation.strip(), "recorded": now()})
        save(folder, offer, new=False)
        return offer


def revoke(folder: pathlib.Path, offer_id: int) -> dict:
    with task_lock(folder):
        offer = load(folder, offer_id)
        transition(offer, "revoke")
        save(folder, offer, new=False)
        return offer


def read_input(source: str) -> dict:
    raw = sys.stdin.buffer.read() if source == "-" else pathlib.Path(source).read_bytes()
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_fields)
    except (UnicodeError, ValueError) as exc:
        raise OfferError(f"the offer input is not JSON ({exc})") from None


def agreement_missing(folder: pathlib.Path) -> str | None:
    """Agreement before offer (VISUAL-REVIEW.md "The gates"): why `offer create` must wait, or None when the task's
    checkpoint records the agreement as agreed, waived, legacy or not required (a lightweight edit or a one-ticket
    offer). The line is read by the hook's own parser (phase_gate.agreement_line_problem); a missing PLAN.md, a
    missing line or a parser that can't be loaded refuses."""
    try:
        plan = (folder / "PLAN.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return f"{folder.name} has no readable PLAN.md, so its agreement (gate one) can't be checked"
    gate_file = pathlib.Path(__file__).resolve().parents[3] / "hooks" / "phase_gate.py"
    try:
        spec = importlib.util.spec_from_file_location("workflow_axa_offer_gate", gate_file)
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        problem = gate.agreement_line_problem(gate.checkpoint(plan))
    except Exception as exc:  # a missing or broken parser refuses, with the reason
        return f"the agreement parser ({gate_file}) can't be loaded ({type(exc).__name__}: {exc})"
    return f"the checkpoint of {folder.name} {problem}" if problem else None


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="record.py offer", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("create", "list"):
        p = sub.add_parser(name)
        p.add_argument("task")
        if name == "create":
            p.add_argument("source")
    for name in ("revise", "extend", "derive"):
        p = sub.add_parser(name)
        p.add_argument("task")
        p.add_argument("id", type=int)
        p.add_argument("source")
    for name in ("present", "show", "revoke"):
        p = sub.add_parser(name)
        p.add_argument("task")
        p.add_argument("id", type=int)
        if name == "present":
            p.add_argument("--root", type=pathlib.Path)
            p.add_argument("--question", action="store_true", help="the variant for the question tool's text")
            p.add_argument("--full", action="store_true", help="switch a draft revision to the full presentation")
    p = sub.add_parser("presentation")
    p.add_argument("task")
    p.add_argument("id", type=int)
    p.add_argument("decision", choices=DECISIONS)
    p = sub.add_parser("approve")
    p.add_argument("task")
    p.add_argument("id", type=int)
    p.add_argument("--session", required=True)
    p.add_argument("--turn", required=True)
    p.add_argument("--presentation", required=True)
    args = parser.parse_args(argv)
    try:
        folder = folder_of(args.task)
        if args.command == "create":
            missing = agreement_missing(folder)
            if missing:
                raise OfferError(f"{missing}. An offer comes after the owner's agreement (workflow-clarify step 4); a "
                                 "lightweight edit or a one-ticket offer records `not required`. Record the answer on "
                                 "the `- Agreement (gate one):` line with record.py set-line, then create the offer.")
            offer = create(folder, read_input(args.source))
        elif args.command in ("revise", "extend"):
            notes = []
            offer = (revise if args.command == "revise" else extend)(folder, args.id, read_input(args.source), notes)
            for note in notes:
                print(note)
            print(f"offer #{args.id} superseded by #{offer['id']}")
        elif args.command == "derive":
            offer = derive(folder, args.id, read_input(args.source))
        elif args.command == "present":
            offer = load(folder, args.id)
            if args.full:
                with task_lock(folder):
                    offer = load(folder, args.id)
                    if offer["state"] != "draft":
                        raise OfferError("only a draft can switch to a full presentation")
                    if offer.get("presentation_format") == 6:
                        offer["presentation_format"] = 5
                        save(folder, offer, new=False)
            if offer["state"] in ("superseded", "revoked"):
                raise OfferError(f"offer #{args.id} is {offer['state']}; present the current offer")
            print(css_line(args.root))
            print()
            text = presentation(offer, folder, question=args.question)
            print(text.strip() if args.question else text, end="" if args.question else "\n")
            return 0
        elif args.command == "presentation":
            offer = set_presentation(folder, args.id, args.decision)
        elif args.command == "approve":
            offer = approve(folder, args.id, args.session, args.turn, args.presentation)
        elif args.command == "revoke":
            offer = revoke(folder, args.id)
        elif args.command == "show":
            print(json.dumps(load(folder, args.id), indent=2, ensure_ascii=False))
            return 0
        else:
            for offer in all_offers(folder):
                print(f"#{offer['id']} {offer['state']} {offer['hash']} {offer['canonical']['behaviour'][:80]}")
            return 0
        print(f"offer #{offer['id']} {offer['state']} ({offer['hash']})")
        return 0
    except OfferError as exc:
        print(f"BLOCKED: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
