"""tests/hook_harness.py: the in-process run of hooks/approval.py gives the same decision, and the same refusal
text, as the process the host starts, on representative events drawn from tests/test_approval_hook.py and
tests/test_bypass_corpus.py. Each scenario is decided in-process first (fresh state) and then by a process, each
with its own gate cache, so neither reads the other's cache entries."""
from __future__ import annotations

import base64
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from hook_harness import InProcessHook, InProcessMixin, run_subprocess
from test_approval_hook import OFFER, ROOT, TASK, ApprovalHookCase, Rows, offers

T3_DELEGATE = ("Delegated task node:delegated-task:command%3Amcp%3Aabc%3Adelegate-task%3Adef (Review pass) in child "
               "thread thread:delegated-task:command%3Amcp%3Aabc%3Adelegate-task%3Adef [completed]:\nOnly the tests "
               "change; I revoke that, not approved.")
T3_AGENT = '[T3 Code: the agent in T3 thread "00000000-0000-0000-0000-000000000000" sent this message, not the user.]'
TIMINGS: dict[str, float] = {"in-process": 0.0, "process": 0.0, "events": 0}


def tearDownModule():
    if TIMINGS["events"]:
        n = TIMINGS["events"]
        sys.stderr.write(f"\n[hook_inprocess] {n} events: in-process {TIMINGS['in-process'] / n * 1000:.0f} ms/event, "
                         f"process {TIMINGS['process'] / n * 1000:.0f} ms/event\n")


def encoded(command: str) -> str:
    return base64.b64encode(command.encode("utf-16-le")).decode("ascii")


class SameDecisionBothWays(ApprovalHookCase):

    def approved(self):
        rows = self.presented()
        rows.owner("yes")
        return rows

    def scenarios(self):
        """(name, rows builder, event kwargs, expected: None for allow or a refusal fragment)."""
        repo, vat = self.repo, str(self.repo / "src/vat.ts")
        edit_other = {"data": {"file_path": str(repo / "src/other.ts"), "old_string": "a", "new_string": "b"}}
        question = "Offer:\n" + self.rendering()

        def button(value):
            def build():
                rows = Rows().router()
                tool = rows.ask(question, ["Show review.html first", "Approve from this summary"])
                rows.answer(tool, question, value)
                return rows
            return build

        def then(*said):
            def build():
                rows = self.approved()
                for words in said:
                    rows.owner(words)
                return rows
            return build

        def answered(words):
            def build():
                rows = self.presented()
                rows.owner(words)
                return rows
            return build

        bash = lambda c: {"tool": "Bash", "data": {"command": c}}  # noqa: E731
        ps = lambda c: {"tool": "PowerShell", "data": {"command": c}}  # noqa: E731
        return [
            ("typed yes, offered file", then(), {}, None),
            ("typed yes, other file", then(), edit_other, "needs an approved offer"),
            ("never presented", lambda: Rows().router(), {}, "needs an approved offer"),
            ("qualified yes", answered("yes but don't touch the database"), {}, "not one of the approval forms"),
            ("button approve", button("Approve from this summary (Recommended)"), {}, None),
            ("button report", button("Show review.html first"), {}, "review.html first"),
            ("slash approve", answered(f"/approve {self.offer['id']}"), {}, None),
            ("stop after approval", then("stop"), {}, "stopped the work"),
            ("revoke after approval", then("I revoke that, not approved"), {}, "withdraws it"),
            ("narrowing after approval", then("only change the tests"), {}, "may narrow it"),
            ("T3 delegate report after approval", then(T3_DELEGATE), {}, None),
            ("T3 agent says yes", answered(T3_AGENT + "\n\nyes"), {}, "needs an approved offer"),
            ("fast path git status", lambda: Rows().router(), bash("git status"), None),
            ("rm without approval", lambda: Rows().router(), bash("rm src/vat.ts"), "needs an approved offer"),
            ("rm approved", then(), bash("rm src/vat.ts"), None),
            ("substitution", then(), bash("echo $(rm src/vat.ts)"), "can't place this write"),
            ("encoded PowerShell", then(), ps(f"powershell -EncodedCommand {encoded('Remove-Item src/vat.ts')}"),
             "can't place this write"),
            ("PowerShell Remove-Item approved", then(), ps("Remove-Item src/vat.ts"), None),
            ("offer record write", then(), {"tool": "Write", "data": {
                "file_path": str(self.folder / "offers/offer-9.json"), "content": "{}"}}, "offer record"),
            ("owner-only command", then(), bash(f"python {ROOT.as_posix()}/skills/workflow/scripts/global_policy.py "
                                                "--apply"), "only the owner"),
            ("signing key write", then(), {"tool": "Write", "data": {  # the key, not the cache: each run has its own
                "file_path": str(self.base / "axa-home/hook-key"), "content": "00"}}, "only the hooks write"),
            ("Read tool", lambda: Rows().router(), {"tool": "Read", "data": {"file_path": vat}}, None),
            ("no workflow in the session", lambda: Rows().say("hello"), {}, None),
        ]

    def test_in_process_and_process_agree(self):
        home = self.base / "axa-home"
        for name, build, kwargs, expected in self.scenarios():
            with self.subTest(name):
                event = self.event(build(), **kwargs)
                inproc_cache, proc_cache = tempfile.mkdtemp(dir=self.base), tempfile.mkdtemp(dir=self.base)
                hook = InProcessHook(inproc_cache, self.settings, home)
                started = time.perf_counter()
                inside = hook(event)
                middle = time.perf_counter()
                outside = run_subprocess(event, proc_cache, self.settings, home)
                ended = time.perf_counter()
                TIMINGS["in-process"] += middle - started
                TIMINGS["process"] += ended - middle
                TIMINGS["events"] += 1
                self.assertEqual(hook.returncode, 0)
                self.assertEqual(inside is None, outside is None, f"in-process {inside!r} vs process {outside!r}")
                self.assertEqual(inside, outside)  # the whole refusal text, not only its first words
                if expected is None:
                    self.assertIsNone(inside)
                else:
                    self.assertIn(expected, inside or "")

    def test_non_hook_input_is_allowed_both_ways(self):
        hook = InProcessHook(self.cache, self.settings, self.base / "axa-home")
        for raw in ("not json", "[]", '{"hook_event_name": "PostToolUse", "tool_name": "Edit"}'):
            with self.subTest(raw=raw):
                self.assertEqual(hook.output(raw), "")

    def test_the_harness_restores_what_it_changed(self):
        from hook_harness import load_approval
        store = load_approval().store  # lib/state.py
        before = (dict(os.environ), store.CACHE_DIR, list(store._HOOK_KEY), sys.stdin, sys.stdout)
        InProcessHook(self.cache, self.settings, self.base / "axa-home")(self.event(self.approved()))
        self.assertEqual(before, (dict(os.environ), store.CACHE_DIR, list(store._HOOK_KEY), sys.stdin, sys.stdout))


class InProcessCaseStillDecides(InProcessMixin, ApprovalHookCase):
    """The mixin route: an ApprovalHookCase whose run_hook is in-process."""

    def test_presented_and_approved(self):
        rows = self.presented()
        rows.owner("yes")
        self.allowed(rows)
        self.denied(rows, "needs an approved offer that lists src/other.ts",
                    data={"file_path": str(self.repo / "src/other.ts"), "old_string": "a", "new_string": "b"})


if __name__ == "__main__":
    unittest.main()
