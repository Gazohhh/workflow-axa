"""Offers x sessions x worktrees: a bounded explicit-state model of which writes an approved offer allows, the Python
twin of docs/formal/OfferScope.tla (which needs TLC and isn't run offline).

Small domains: two tasks, two roots (the main checkout and a linked worktree of the same repository), two concrete
files plus a folder scope, two sessions, at most MAX_OFFERS offers. Actions: create an offer, present and approve it
in a session (the presentation moves the session onto the offer's task), revoke it, supersede it with a revision,
switch a session's task, and write. A write's decision comes from a `decide` function; the safety property is
checked on every write in every reachable state:

  WriteSafe     an allowed write has an approved offer (so neither superseded nor revoked) of the session's own task,
                stored under the session's own root, that covers the file, and the write lands in that root.
  Immediate     the decision reads the offer states as they are now, so a revoke or supersede in one session holds
                for the next write of every session (a decide that reads a cache breaks WriteSafe).

`decide` variants: INTENDED (the property as a rule), and the mutations that reproduce past incidents. The test
module adds CODE, a decide that calls the hook's own `covers` and `nearest_first` the way rest_of_call does."""
from __future__ import annotations

from collections import namedtuple
from itertools import combinations

TASKS = ("t1", "t2")
ROOTS = ("main", "wt")
SCOPES = ("src/a.ts", "docs/b.md", "src/")  # what an offer may list
FILES = ("src/a.ts", "docs/b.md")  # what a write may target
SESSIONS = ("s1", "s2")
MAX_OFFERS = 2

Offer = namedtuple("Offer", "task root paths state")  # paths: a sorted tuple of SCOPES entries
Session = namedtuple("Session", "root task cache")  # cache: offer ids approved when this session last looked
World = namedtuple("World", "offers sessions")


def covers_model(scope: str, file: str) -> bool:
    """The model's own coverage: the same file, or a folder scope containing it."""
    return scope == file or scope.endswith("/") and file.startswith(scope)


def safe(world: World, s: int, file: str, root: str) -> bool:
    session = world.sessions[s]
    return root == session.root and any(
        o.state == "approved" and o.task == session.task and o.root == session.root
        and any(covers_model(scope, file) for scope in o.paths) for o in world.offers)


def decide_intended(world: World, s: int, file: str, root: str) -> bool:
    return safe(world, s, file, root)


def decide_any_task(world: World, s: int, file: str, root: str) -> bool:
    """Mutation: an approved offer of any task in the session's root authorises (task A's approval allows task B)."""
    session = world.sessions[s]
    return root == session.root and any(o.state == "approved" and o.root == root
                                        and any(covers_model(p, file) for p in o.paths) for o in world.offers)


def decide_any_root(world: World, s: int, file: str, root: str) -> bool:
    """Mutation: offers read from every checkout and the write's place not checked (an approval in the main checkout
    allows writes in a linked worktree)."""
    session = world.sessions[s]
    return any(o.state == "approved" and o.task == session.task and any(covers_model(p, file) for p in o.paths)
               for o in world.offers)


def decide_cached(world: World, s: int, file: str, root: str) -> bool:
    """Mutation: the session trusts the approvals it saw when it last approved, not the states on disk now."""
    session = world.sessions[s]
    return root == session.root and any(
        world.offers[i].task == session.task and world.offers[i].root == root
        and any(covers_model(p, file) for p in world.offers[i].paths) for i in session.cache)


decide_cached.needs_cache = True


def initial_worlds():
    """Every placement of the two sessions (both in one root, or one each), without a task yet."""
    for roots in (("main", "main"), ("main", "wt"), ("wt", "main"), ("wt", "wt")):
        yield World((), tuple(Session(r, None, ()) for r in roots))


SCOPE_SETS = tuple(tuple(sorted(c)) for n in (1, 2) for c in combinations(SCOPES, n))
SMALL_SCOPE_SETS = tuple((scope,) for scope in SCOPES)  # one scope per offer: the default bound


def successors(world: World, max_offers: int = MAX_OFFERS, scope_sets=SMALL_SCOPE_SETS, track_cache: bool = False):
    """(action label, next world) for every enabled action except writes. A session's cache is kept only when the
    decide under check reads it, so the other checks don't multiply worlds that differ only there."""
    offers, sessions = world.offers, world.sessions
    if len(offers) < max_offers:
        for task in TASKS:
            for root in ROOTS:
                for paths in scope_sets:
                    yield (f"create {task} {root} {list(paths)}",
                           World(offers + (Offer(task, root, paths, "draft"),), sessions))
    for i, o in enumerate(offers):
        if o.state in ("draft", "approved"):
            for s, session in enumerate(sessions):
                if session.root == o.root and o.state == "draft":  # presented and approved in that session
                    approved = offers[:i] + (o._replace(state="approved"),) + offers[i + 1:]
                    seen = tuple(j for j, x in enumerate(approved) if x.state == "approved") if track_cache else ()
                    moved = sessions[:s] + (Session(session.root, o.task, seen),) + sessions[s + 1:]
                    yield f"s{s + 1} approves #{i}", World(approved, moved)
            yield f"revoke #{i}", World(offers[:i] + (o._replace(state="revoked"),) + offers[i + 1:], sessions)
            if len(offers) < max_offers:
                for paths in scope_sets:
                    if paths != o.paths:
                        old = offers[:i] + (o._replace(state="superseded"),) + offers[i + 1:]
                        yield (f"supersede #{i} with {list(paths)}",
                               World(old + (Offer(o.task, o.root, paths, "draft"),), sessions))
    for s, session in enumerate(sessions):
        for task in TASKS:
            if session.task != task:
                yield f"s{s + 1} switches to {task}", World(offers, sessions[:s] + (session._replace(task=task),)
                                                             + sessions[s + 1:])


def check(decide, max_offers: int = MAX_OFFERS, scope_sets=SMALL_SCOPE_SETS, first_only: bool = False,
          max_states: int | None = None, prop=None) -> dict:
    """Breadth first over every reachable world; at each, every session tries every file in every root. Returns the
    number of worlds and write decisions, and the shortest trace to each violation found; `first_only` stops at the
    first (shortest) one. `prop` replaces `safe` as the property checked."""
    prop = prop or safe
    track = getattr(decide, "needs_cache", False)
    frontier = [(w, (f"s1 in {w.sessions[0].root}, s2 in {w.sessions[1].root}",)) for w in initial_worlds()]
    seen = {w for w, _ in frontier}
    decisions, broken = 0, []
    while frontier:
        nxt = []
        for world, trace in frontier:
            for s in range(len(world.sessions)):
                for file in FILES:
                    for root in ROOTS:
                        decisions += 1
                        if decide(world, s, file, root) and not prop(world, s, file, root):
                            broken.append(trace + (f"s{s + 1} writes {file} in {root}: allowed",))
                            if first_only:
                                return {"worlds": len(seen), "decisions": decisions, "broken": broken}
            for label, after in successors(world, max_offers, scope_sets, track):
                if after not in seen:
                    seen.add(after)
                    nxt.append((after, trace + (label,)))
            if max_states and len(seen) > max_states:
                raise RuntimeError("state bound exceeded")
        frontier = nxt
    broken.sort(key=len)
    return {"worlds": len(seen), "decisions": decisions, "broken": broken}
