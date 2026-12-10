"""Reference models of the approval logic (tests/model/) checked by bounded exhaustive search, then compared with the
real code: hooks/approval.py `fold` and `paused` (loaded as a module, as test_approval_hook does; the hook is not
changed here) and offers.py `_covers` with the hook's `offer_covers` and `nearest_first`.

A disagreement between a model and the code is a candidate bug. Each one found (S1, D1, D2, G1) is fixed and keeps
its test with its minimal sequence and the reason; the sweeps fail on any disagreement that is not listed as
intended (KNOWN_COVER_DIFFERENCES)."""
from __future__ import annotations

import fnmatch
import importlib.util
import itertools
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "model"))
import approval_model as am  # noqa: E402
import offer_scope_model as sm  # noqa: E402

CACHE = tempfile.TemporaryDirectory()


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look their module up while it loads
    spec.loader.exec_module(module)
    return module


# The hook reads the cache folder once, when it loads. Set it only for the load: discovery imports every test module
# before any test runs, so a value left in os.environ here leaked into every later module's hook processes and their
# hook log (test_duplicate_skills_hook then saw "hook errors" at SessionStart).
_old_cache = os.environ.get("WORKFLOW_AXA_GATE_CACHE")
os.environ["WORKFLOW_AXA_GATE_CACHE"] = CACHE.name
try:
    hook = _load("approval_model_under_test", ROOT / "hooks/approval.py")
    offers = _load("workflow_axa_offers_model", ROOT / "skills/workflow/scripts/offers.py")
finally:
    if _old_cache is None:
        os.environ.pop("WORKFLOW_AXA_GATE_CACHE", None)
    else:
        os.environ["WORKFLOW_AXA_GATE_CACHE"] = _old_cache


def tearDownModule():
    CACHE.cleanup()


# --------------------------------------------------------------------------------------------------------------
# The models alone
# --------------------------------------------------------------------------------------------------------------

def raw_fold_violations(depth: int, step=am.fold_step) -> list:
    """Every sequence enumerated one by one (no merging of equal states), invariants checked along each."""
    found = []
    for length in range(1, depth + 1):
        for seq in itertools.product(am.FOLD_ALPHABET, repeat=length):
            state, watch = am.FOLD_START, am.Watch(False, False)
            for event in seq:
                after, watch_after = step(state, event), am.watch_step(watch, event)
                found += am.fold_invariants(state, watch, event, after, watch_after)
                state, watch = after, watch_after
    return found


class FoldModel(unittest.TestCase):

    def test_every_sequence_up_to_seven_events_keeps_the_invariants(self):
        result = am.check_fold(7)
        self.assertEqual(result["broken"], [])
        self.assertEqual(result["sequences"], sum(13 ** k for k in range(1, 8)))

    def test_the_merged_search_agrees_with_plain_enumeration(self):
        self.assertEqual(raw_fold_violations(4), [])

    def test_the_checker_finds_an_approval_counted_while_a_report_is_owed(self):
        table = {**am.FOLD_TABLE, "approve": [(am.ANY, am.FOLD_TABLE["approve"][1][1])]}

        def step(state, event):
            return am.fold_step(state, event) if event.startswith("group:") else am._apply(table, state, event)
        broken = am.check(am.FOLD_START, step, am.FOLD_ALPHABET, am.fold_invariants, 3, am.Watch(False, False),
                          am.watch_step)["broken"]
        self.assertEqual(broken[0][0], ("report", "approve"))

    def test_the_checker_finds_a_restrict_that_widens(self):
        table = {**am.FOLD_TABLE, "restrict": [(am.ANY, {"approved": True})]}

        def step(state, event):
            return am.fold_step(state, event) if event.startswith("group:") else am._apply(table, state, event)
        broken = am.check(am.FOLD_START, step, am.FOLD_ALPHABET, am.fold_invariants, 3, am.Watch(False, False),
                          am.watch_step)["broken"]
        self.assertEqual(broken[0][0], ("restrict",))


class PauseModel(unittest.TestCase):

    def test_every_sequence_up_to_seven_events_keeps_the_invariants(self):
        result = am.check_pause(7)
        self.assertEqual(result["broken"], [])
        self.assertEqual(result["sequences"], sum(14 ** k for k in range(1, 8)))

    def test_the_checker_finds_a_button_approval_that_does_not_lift(self):
        table = {**am.PAUSE_TABLE, "button-approve": [(am.ANY, {"open": False})]}
        broken = am.check(am.PAUSE_START, lambda s, n: am._apply(table, s, am.PAUSE_EVENTS[n][1]), am.PAUSE_ALPHABET,
                          am.pause_invariants, 3)["broken"]
        self.assertEqual(broken[0][0], ("P", "QA"))


# --------------------------------------------------------------------------------------------------------------
# The models against hooks/approval.py
# --------------------------------------------------------------------------------------------------------------

REASONS = {"": "", hook.UNORDERED: "unordered", "OTHER": "other", "the owner asked to see review.html first": "report"}


def real_fold(seq) -> tuple:
    """`fold` over one session's dated facts; a group puts its second kind in a second session at the same instant,
    which timeline() can't order."""
    first, second = [], []
    for i, event in enumerate(seq):
        kinds = event[6:].split("+") if event.startswith("group:") else [event]
        for target, kind in zip((first, second), kinds):
            detail = [f"turn{i}", f"presentation{i}"] if kind == "approve" else "OTHER" if kind == "other" else "w"
            target.append(["", kind, detail, float(i + 1), float(i + 1)])
    sessions = {"a": hook.Facts(facts=first, end=1000.0)}
    if second:
        sessions["b"] = hook.Facts(facts=second, end=1000.0)
    status = hook.fold(sessions)
    reason = status.reason
    code = REASONS.get(reason) or ("report_first" if reason.startswith("the owner asked to see review.html first;")
                                   else "revoked" if reason.startswith("a later owner message withdraws") else reason)
    return status.approved, bool(status.suspended), status.stopped, code


def model_fold(seq) -> tuple:
    state = am.fold_run(seq)
    return state.approved, state.suspended, state.stopped, state.reason


class FoldAgreesWithTheHook(unittest.TestCase):

    def test_every_sequence_of_up_to_four_events_and_groups(self):
        bad = [seq for n in range(1, 5) for seq in itertools.product(am.FOLD_ALPHABET, repeat=n)
               if real_fold(seq) != model_fold(seq)]
        self.assertEqual(bad[:5], [])

    def test_every_sequence_of_five_single_events(self):
        bad = [seq for seq in itertools.product(am.FOLD_EVENTS, repeat=5) if real_fold(seq) != model_fold(seq)]
        self.assertEqual(bad[:5], [])


QUESTION = [{"question": "## What you are asked to approve\n\n...\n\n`Offer #1 · 0123456789abcdef · task t`"}]
PLAIN_QUESTION = [{"question": "Which colour?"}]
TYPED = {"P": "stop", "R": "continue", "REP": "show report", "TA": "/approve 1", "TV": "approve", "TW": "yes",
         "TL": "Approve from this summary", "TX": "make it blue"}


def concrete(seq) -> list:
    """The events read_events would produce for each model event."""
    out = []
    for i, name in enumerate(seq):
        uuid = f"u{i}"
        if name in TYPED:
            out.append(hook.Event("user", uuid, TYPED[name]))
        elif name == "T":
            out += [hook.Event("text", uuid, "offer text"), hook.Event("offer_shown", uuid, "1")]
        elif name == "X":
            out.append(hook.Event("text", uuid, "Working on it."))
        elif name == "SH":
            out.append(hook.Event("text", uuid, "See docs/plans/t/review.html"))
        else:
            questions = PLAIN_QUESTION if name == "NQA" else QUESTION
            out.append(hook.Event("question", uuid, tool_id=f"q{i}", questions=questions))
            if name != "NQA":
                out.append(hook.Event("offer_asked", uuid, tool_id=f"q{i}", questions=questions))
            value = {"QO": "Change something", "NQA": "Approve"}.get(name, "Approve from this summary (Recommended)")
            out.append(hook.Event("answer", uuid, tool_id=f"q{i}", questions=questions,
                                  answers={questions[0]["question"]: value}))
    return out


class PausedAgreesWithTheHook(unittest.TestCase):

    def test_every_sequence_of_up_to_four_events_agrees(self):
        """D1 and D2 are fixed: paused() now reads approvals as decide() does and keeps the pause while a report is
        owed, so the hook and the model agree on every sequence (no known differences remain)."""
        bad = [seq for n in range(1, 5) for seq in itertools.product(am.PAUSE_ALPHABET, repeat=n)
               if hook.paused(concrete(seq)) != am.pause_run(seq).paused]
        self.assertEqual(bad[:5], [])

    def check(self, seq):
        self.assertEqual(hook.paused(concrete(seq)), am.pause_run(seq).paused, " → ".join(
            am.PAUSE_EVENTS[n][0] for n in seq))

    def test_agree_pause_then_button_approve(self):
        self.check(("P", "QA"))

    def test_agree_pause_then_slash_approve_after_a_text_presentation(self):
        self.check(("P", "T", "TA"))

    def test_d1_a_typed_yes_to_a_presented_offer_lifts_the_pause(self):
        """Fixed bug D1: decide() records "yes" after a text presentation as an approval (APPROVE_WORDS), but
        paused() lifted only on `/approve <N>` or a resume word, so the session stayed stopped after a valid approval."""
        self.check(("P", "T", "TW"))

    def test_d1_the_typed_button_label_lifts_the_pause(self):
        """Fixed bug D1: the typed label "Approve from this summary" approves (C-OFFER-3) but lifted nothing."""
        self.check(("P", "T", "TL"))

    def test_d2_an_approval_while_the_report_is_owed_does_not_lift_the_pause(self):
        """Fixed bug D2: fold() refuses an approval while the asked-for report is owed, but paused() lifted the
        stop on it, so writes were refused with the wrong reason. Now the pause holds and its refusal names the report."""
        self.check(("P", "T", "REP", "QA"))

    def test_d1_every_approval_word_lifts_the_pause(self):
        """Fixed bug D1, all forms: which of APPROVE_WORDS, typed after a presentation, leave the session paused."""
        stuck = sorted(word for word in hook.APPROVE_WORDS
                       if hook.paused(concrete(("P", "T"))[:] + [hook.Event("user", "w", word)]))
        self.assertEqual(stuck, [])


# --------------------------------------------------------------------------------------------------------------
# Offers x sessions x worktrees
# --------------------------------------------------------------------------------------------------------------

def decide_code(world, s: int, file: str, root: str) -> bool:
    """The decision of rest_of_call for one file target, with the hook's own pure parts: another_worktree refuses a
    write that lands outside the session's root; project_offers reads the offers of the session's root; validated
    keeps the approved ones (modelled by the state); own_task_offers keeps the session's own task's (S1); offer_covers()
    decides."""
    session = world.sessions[s]
    if root != session.root:
        return False
    usable = [(o.task, {"task": o.task, "canonical": {"paths": list(o.paths)}})
              for o in world.offers if o.root == session.root and o.state == "approved"]
    return any(hook.offer_covers(offer, file) for offer in hook.own_task_offers(usable, session.task))


class OfferScope(unittest.TestCase):

    def test_the_intended_rule_is_safe_in_every_reachable_world(self):
        result = sm.check(sm.decide_intended)
        self.assertEqual(result["broken"], [])
        self.assertGreater(result["worlds"], 30000)

    def test_the_checker_finds_each_past_incident(self):
        for decide, last in ((sm.decide_any_task, "s2 writes src/a.ts in main: allowed"),
                             (sm.decide_any_root, "s1 writes src/a.ts in wt: allowed"),
                             (sm.decide_cached, "s1 writes src/a.ts in main: allowed")):
            with self.subTest(decide.__name__):
                broken = sm.check(decide, first_only=True)["broken"]
                self.assertEqual(broken[0][-1], last)
        self.assertIn("revoke #0", sm.check(sm.decide_cached, first_only=True)["broken"][0])

    def test_the_hook_meets_the_property_except_the_task_check(self):
        """With "of the session's own task" left out, the code's decision is safe: other roots, drafts, revoked and
        superseded offers never authorise, and a revoke holds for the next write of every session."""
        def safe_any_task(world, s, file, root):
            session = world.sessions[s]
            return root == session.root and any(
                o.state == "approved" and o.root == root and any(sm.covers_model(p, file) for p in o.paths)
                for o in world.offers)
        self.assertEqual(sm.check(decide_code, prop=safe_any_task)["broken"], [])

    def test_s1_an_approved_offer_authorises_only_sessions_on_its_own_task(self):
        """Fixed bug S1: rest_of_call kept every task's validated offers in `usable` (nearest_first only ordered
        them), so a session on task t2, or on no task, could write a file that task t1's approved offer covers.
        Minimal trace: s1 and s2 in main; create t1 main [src/a.ts]; s1 approves #0; s2 writes src/a.ts in main.
        Now own_task_offers keeps only the session's own task's offers (none for a session on no task)."""
        self.assertEqual(sm.check(decide_code, first_only=True)["broken"], [])


def segment_glob(scope: str, file: str) -> bool:
    """An independent reading of offer path scopes: an exact path, a folder `dir/` (with the folder itself), or a
    glob where `*` and `?` stay inside one folder name and a whole `**` segment matches any number of folders."""
    if scope.endswith("/"):
        return file.startswith(scope) or file == scope[:-1]

    def match(pattern, parts):
        if not pattern:
            return not parts
        if pattern[0] == "**":
            return any(match(pattern[1:], parts[i:]) for i in range(len(parts) + 1))
        return bool(parts) and fnmatch.fnmatchcase(parts[0], pattern[0]) and match(pattern[1:], parts[1:])
    return match(scope.split("/"), file.split("/"))


FILES = ["src/a.ts", "src/b.ts", "src/x/c.ts", "docs/b.md", "src", "srcx/a.ts", "src/a.tsx"]
SCOPES = FILES + ["src/", "src/*.ts", "src/**", "src/**/c.ts", "src/**/a.ts", "**/*.ts", "src/?.ts", "src/*", "*.md",
                  "docs/*.md", "src/**.ts"]
KNOWN_COVER_DIFFERENCES = {
    # G1 fixed: `src/**/a.ts` now covers src/a.ts (zero folders) and `src/**.ts` no longer reaches src/x/c.ts.
    ("src/**", "src"): "narrower on purpose: a trailing `**` needs at least one name below (fails closed)",
}


class CoversCrossCheck(unittest.TestCase):

    def test_the_model_domain_agrees_with_offers_covers(self):
        for scope in sm.SCOPES:
            for file in sm.FILES:
                with self.subTest(scope=scope, file=file):
                    self.assertEqual(offers._covers(scope, file), sm.covers_model(scope, file))

    def test_covers_differs_from_segment_globs_only_where_known(self):
        found = {(s, f) for s in SCOPES for f in FILES if offers._covers(s, f) != segment_glob(s, f)}
        self.assertEqual(found, set(KNOWN_COVER_DIFFERENCES))

    def test_g1_a_double_star_inside_a_name_stays_in_its_folder(self):
        """Fixed bug G1 (scope widening, low severity): `src/**.ts` covered src/x/c.ts; `**` now crosses folders
        only as a whole segment (offers._glob documents it), and a whole `**` segment may match no folder."""
        self.assertFalse(offers._covers("src/**.ts", "src/x/c.ts"))
        self.assertTrue(offers._covers("src/**.ts", "src/b.ts"))
        self.assertTrue(offers._covers("src/**/a.ts", "src/a.ts"))
        self.assertTrue(offers._covers("src/**/a.ts", "src/x/y/a.ts"))
        self.assertFalse(offers._covers("src/**", "src"))


if __name__ == "__main__":
    unittest.main()
