"""An executable reference model of the approval facts in hooks/approval.py: `fold` (one offer's facts from every
session, in time order) and `paused` (this session's stop and continue). Both are explicit transition tables written
from the documented intent (C-OFFER-3, C-OFFER-5, the docstrings of fold and paused), not copied from the code. A
bounded checker walks every event sequence up to a length and checks the invariants; tests/test_offer_model.py
also drives the real functions with the same sequences and compares.

Nothing here imports the hook; the concrete events for the real functions are built in the test."""
from __future__ import annotations

from collections import namedtuple

# ---------------------------------------------------------------------------------------------------------------
# fold: the approval state of one offer
# ---------------------------------------------------------------------------------------------------------------

FOLD_EVENTS = ("report", "shown", "approve", "other", "revoke", "restrict", "pause", "resume")
# An unordered group: facts of two sessions whose order can't be known. Representative pairs of different kinds.
GROUPS = (("approve", "revoke"), ("pause", "resume"), ("report", "shown"), ("approve", "report"), ("approve", "pause"))
FOLD_ALPHABET = FOLD_EVENTS + tuple("group:" + "+".join(g) for g in GROUPS)

Fold = namedtuple("Fold", "approved owed suspended stopped reason")
FOLD_START = Fold(False, False, False, False, "")

ANY = {}
# event -> rows of (guard, changes); the first row whose guard matches the state applies. A guard lists fields
# and the values they must have.
FOLD_TABLE = {
    "report": [(ANY, {"owed": True, "approved": False, "reason": "report"})],
    "shown": [(ANY, {"owed": False})],
    "approve": [({"owed": True}, {"reason": "report_first"}),  # blocked: the report is owed
                (ANY, {"approved": True, "suspended": False, "stopped": False, "reason": ""})],
    "other": [(ANY, {"approved": False, "reason": "other"})],
    "revoke": [({"approved": True}, {"approved": False, "reason": "revoked"}), (ANY, {})],
    "restrict": [({"approved": True}, {"suspended": True}), (ANY, {})],
    "pause": [(ANY, {"stopped": True})],
    "resume": [(ANY, {"stopped": False})],
}


def _apply(table: dict, state, event: str):
    for guard, changes in table[event]:
        if all(getattr(state, k) == v for k, v in guard.items()):
            return state._replace(**changes)
    raise AssertionError(f"no row for {event} in {state}")


def fold_step(state: Fold, event: str) -> Fold:
    """One event; a group leaves the offer unapproved and unsuspended, the report owed if any member asked for it,
    and stopped if any member stopped."""
    if event.startswith("group:"):
        kinds = set(event[6:].split("+"))
        return Fold(False, state.owed or "report" in kinds, False, state.stopped or "pause" in kinds, "unordered")
    return _apply(FOLD_TABLE, state, event)


def fold_run(events) -> Fold:
    state = FOLD_START
    for event in events:
        state = fold_step(state, event)
    return state


def grants(state: Fold) -> bool:
    """Whether writes under the offer are allowed (validated(): approved, not suspended, not stopped)."""
    return state.approved and not state.suspended and not state.stopped


# The observer: trace facts kept independently of FOLD_TABLE, from the plain wording of the rules.
Watch = namedtuple("Watch", "live_approve owed")


def watch_step(watch: Watch, event: str) -> Watch:
    kinds = set(event[6:].split("+")) if event.startswith("group:") else {event}
    owed = (watch.owed or "report" in kinds) and not (event == "shown")
    if event == "approve" and not watch.owed:
        return Watch(True, owed)
    if kinds & {"other", "revoke", "report"} or event.startswith("group:"):
        return Watch(False, owed)
    return Watch(watch.live_approve, owed)


def fold_invariants(before: Fold, watch_before: Watch, event: str, after: Fold, watch_after: Watch) -> list[str]:
    """The names of the invariants this step breaks."""
    broken = []
    if after.approved and not watch_after.live_approve:
        broken.append("approved without an approve after the last revoke, other answer, report request or group")
    if after.approved and watch_after.owed:
        broken.append("approved while a report is owed")
    if event == "approve" and watch_before.owed and (after.approved and not before.approved or
                                                     grants(after) and not grants(before)):
        broken.append("an approve counted while a report was owed")
    if event == "restrict" and (after.approved != before.approved or grants(after) and not grants(before)):
        broken.append("restrict widened")
    if before.stopped and not after.stopped and not (event == "resume" or event == "approve" and not watch_before.owed):
        broken.append("a stop lifted without a resume or an approve")
    if (event == "pause" or event.startswith("group:") and "pause" in event) and not after.stopped:
        broken.append("a pause did not stop")
    if event.startswith("group:") and after.approved:
        broken.append("an unordered group approved")
    return broken


# ---------------------------------------------------------------------------------------------------------------
# paused: this session's stop, and what lifts it
# ---------------------------------------------------------------------------------------------------------------

PAUSE_EVENTS = {
    # name: (what it is, kind) -- kind: pause | resume | present | close | report | shown | button-approve |
    # button-other | button-approve-no-offer | typed-approve (an approval form, no resume intent) |
    # typed-approve-resume (an approval form that is also a resume word) | typed-other
    "P": ("the owner types \"stop\"", "pause"),
    "R": ("the owner types \"continue\"", "resume"),
    "T": ("the agent presents offer #1 as text", "present"),
    "X": ("the agent writes other text", "close"),
    "SH": ("the agent's text names the existing report", "shown"),
    "REP": ("the owner types \"show report\"", "report"),
    "QA": ("offer #1 asked with the question tool; the owner clicks Approve from this summary", "button-approve"),
    "QO": ("offer #1 asked with the question tool; the owner clicks Change something", "button-other"),
    "NQA": ("a question without an offer; the owner clicks Approve", "button-approve-no-offer"),
    "TA": ("the owner types \"/approve 1\"", "typed-approve"),
    "TV": ("the owner types \"approve\"", "typed-approve-resume"),
    "TW": ("the owner types \"yes\"", "typed-approve"),
    "TL": ("the owner types the button label \"Approve from this summary\"", "typed-approve"),
    "TX": ("the owner types \"make it blue\"", "typed-other"),
}
PAUSE_ALPHABET = tuple(PAUSE_EVENTS)

Pause = namedtuple("Pause", "paused open owed")
PAUSE_START = Pause(False, False, False)

# kind -> rows of (guard, changes), as FOLD_TABLE. `open`: offer #1's text presentation still awaits its answer.
PAUSE_TABLE = {
    "pause": [(ANY, {"paused": True, "open": False})],
    "resume": [(ANY, {"paused": False, "open": False})],
    "present": [(ANY, {"open": True})],
    "close": [(ANY, {"open": False})],
    "shown": [(ANY, {"owed": False, "open": False})],
    "report": [({"open": True}, {"owed": True, "open": False}), (ANY, {"open": False})],
    "button-approve": [({"owed": True}, {"open": False}), (ANY, {"paused": False, "open": False})],
    "button-other": [(ANY, {"open": False})],
    "button-approve-no-offer": [(ANY, {"open": False})],
    "typed-approve": [({"open": True, "owed": False}, {"paused": False, "open": False}), (ANY, {"open": False})],
    "typed-approve-resume": [(ANY, {"paused": False, "open": False})],
    "typed-other": [(ANY, {"open": False})],
}


def pause_step(state: Pause, name: str) -> Pause:
    return _apply(PAUSE_TABLE, state, PAUSE_EVENTS[name][1])


def pause_run(names) -> Pause:
    state = PAUSE_START
    for name in names:
        state = pause_step(state, name)
    return state


def effective_approval(state: Pause, name: str) -> bool:
    """An approval that counts (C-OFFER-3), by button or typed alike: of a presented offer, with no report owed."""
    kind = PAUSE_EVENTS[name][1]
    return not state.owed and (kind == "button-approve" or kind.startswith("typed-approve") and state.open)


def pause_invariants(before: Pause, name: str, after: Pause) -> list[str]:
    kind = PAUSE_EVENTS[name][1]
    resume = kind in ("resume", "typed-approve-resume")
    broken = []
    if before.paused and not after.paused and not (resume or effective_approval(before, name)):
        broken.append("a pause lifted without an approval or a resume")
    if before.paused and after.paused and (resume or effective_approval(before, name)):
        broken.append("an approval or resume did not lift the pause")
    if kind == "pause" and not after.paused:
        broken.append("a stop did not pause")
    return broken


# ---------------------------------------------------------------------------------------------------------------
# The bounded checker
# ---------------------------------------------------------------------------------------------------------------

def check(start, step, alphabet, invariants, depth: int, watch=None, watch_step_=None) -> dict:
    """Every event sequence up to `depth` from `start`. Sequences that reach the same (state, observer) continue
    identically, so each is expanded once: the result covers all len(alphabet)**k sequences of each length k. Returns
    {"states": distinct states, "sequences": sequences covered, "broken": [(sequence, invariant)] (shortest first)}."""
    frontier = {(start, watch): ()}
    seen = set(frontier)
    broken = []
    for _ in range(depth):
        nxt = {}
        for (state, obs), path in frontier.items():
            for event in alphabet:
                after = step(state, event)
                obs_after = watch_step_(obs, event) if watch_step_ else None
                found = (invariants(state, obs, event, after, obs_after) if watch_step_
                         else invariants(state, event, after))
                broken += [(path + (event,), b) for b in found]
                key = (after, obs_after)
                if key not in seen:
                    seen.add(key)
                    nxt[key] = path + (event,)
        frontier = nxt
    return {"states": len(seen), "sequences": sum(len(alphabet) ** k for k in range(1, depth + 1)), "broken": broken}


def check_fold(depth: int = 7) -> dict:
    return check(FOLD_START, fold_step, FOLD_ALPHABET, fold_invariants, depth, Watch(False, False), watch_step)


def check_pause(depth: int = 7) -> dict:
    return check(PAUSE_START, pause_step, PAUSE_ALPHABET, pause_invariants, depth)
