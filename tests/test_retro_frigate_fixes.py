"""Fixes R5, R6 and R11 of docs/plans/2026-11-28-retro-frigate-session: the completion baseline can be renewed after
a task moves, `tick` says which word refused it and accepts "0 failed", and `append` numbers V?/S? bullets itself."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "skills/workflow/scripts/record.py"
CHECK = ROOT / "skills/workflow-deliver/scripts/completion_check.py"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


cc = load("completion_check_retro", CHECK)
tr = load("ticket_records_retro", ROOT / "skills/workflow/scripts/ticket_records.py")


def run(script, *args, stdin=None):
    return subprocess.run([sys.executable, "-X", "utf8", "-I", str(script), *map(str, args)],
                          input=stdin, capture_output=True, text=True, encoding="utf-8")


class Rebaseline(unittest.TestCase):
    """R5: a task that moved to a worktree branch renews its baseline; snapshots and reviews stay valid."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.write("src/a.ts", "one\n")
        self.write("src/b.ts", "one\n")
        self.task = self.root / "docs/plans/2026-11-28-t"
        self.task.mkdir(parents=True)
        self.commit("start")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def write(self, rel, text):
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).write_text(text, encoding="utf-8")

    def moved(self):
        """Baseline in the old checkout, review the task's change, then land on a newer upstream commit."""
        cc.baseline(self.root, self.task)
        self.write("src/a.ts", "task\n")
        sid = cc.snapshot(self.root, self.task, ["src/a.ts"])
        (self.task / "FINDINGS.md").write_text(f"- Review {sid}: reviewer-1 (independent) passed: T1\n",
                                               encoding="utf-8")
        self.git("stash", "-q")
        self.write("src/b.ts", "someone else's upstream work\n")
        upstream = self.commit("upstream")
        self.git("update-ref", "refs/remotes/origin/main", upstream)  # the upstream the task moved onto
        self.git("stash", "pop", "-q")
        return upstream

    def test_the_old_baseline_lists_unrelated_upstream_paths(self):
        self.moved()
        self.assertTrue(any("src/b.ts" in p for p in cc.check(self.root, self.task)[0]))

    def test_rebaseline_to_a_commit_keeps_snapshots_and_reviews(self):
        upstream = self.moved()
        old = cc.load(self.task)["base"]
        out = run(CHECK, "rebaseline", self.root, self.task, upstream, "--drop", "src/b.ts")
        self.assertEqual(out.returncode, 0, out.stdout)
        data = cc.load(self.task)
        self.assertEqual(data["base"], upstream)
        self.assertEqual(data["rebased"][0]["base"], old)
        self.assertEqual(data["rebased"][0]["dropped"], ["src/b.ts"])
        self.assertRegex(data["rebased"][0]["date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(cc.check(self.root, self.task)[0], [])
        self.write("src/a.ts", "task, edited after the review\n")
        self.assertIn("changed after its last review snapshot", cc.check(self.root, self.task)[0][0])

    def test_rebaseline_defaults_to_the_merge_base_with_origin_main(self):
        upstream = self.moved()
        self.git("update-ref", "refs/remotes/origin/main", upstream)
        out = run(CHECK, "rebaseline", self.root, self.task, "--drop", "src/b.ts")
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertEqual(cc.load(self.task)["base"], upstream)

    def test_an_unreviewed_drop_into_origin_main_refuses_until_it_is_named(self):
        # second audit, finding 2: origin/main is no proof that a dropped change is someone else's
        upstream = self.moved()
        start = cc.load(self.task)["base"]
        out = run(CHECK, "rebaseline", self.root, self.task, upstream)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("src/b.ts", out.stdout)
        self.assertIn("--drop", out.stdout)
        self.assertNotIn("src/a.ts", out.stdout)  # still counted under the new base
        self.assertEqual(cc.load(self.task)["base"], start)
        out = run(CHECK, "rebaseline", self.root, self.task, upstream, "--drop", "src/a.ts")
        self.assertEqual(out.returncode, 1, out.stdout)  # a name that drops nothing is refused too
        self.assertEqual(cc.load(self.task)["base"], start)

    def test_a_file_restored_to_an_older_main_commit_refuses_without_drop(self):
        # second audit, finding 2: clean at the start, restored by the task to its bytes at an older main commit A
        self.write("src/b.ts", "at A\n")
        older = self.commit("A")
        self.write("src/b.ts", "at B\n")
        main = self.commit("B")
        self.git("update-ref", "refs/remotes/origin/main", main)
        cc.baseline(self.root, self.task)
        self.write("src/b.ts", "at A\n")
        self.assertTrue(any("src/b.ts" in p for p in cc.check(self.root, self.task)[0]))
        out = run(CHECK, "rebaseline", self.root, self.task, older)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("src/b.ts", out.stdout)
        self.assertEqual(cc.load(self.task)["base"], main)
        self.assertTrue(any("src/b.ts" in p for p in cc.check(self.root, self.task)[0]))
        sid = cc.snapshot(self.root, self.task, ["src/b.ts"])  # a passed review of the restored bytes is no exception
        (self.task / "FINDINGS.md").write_text(f"- Review {sid}: reviewer-1 (independent) passed: T1\n",
                                               encoding="utf-8")
        out = run(CHECK, "rebaseline", self.root, self.task, older)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("src/b.ts", out.stdout)
        self.assertEqual(cc.load(self.task)["base"], main)
        out = run(CHECK, "rebaseline", self.root, self.task, older, "--drop", "src/b.ts")
        self.assertEqual(out.returncode, 0, out.stdout)
        data = cc.load(self.task)
        self.assertEqual((data["base"], data["rebased"][-1]["dropped"]), (older, ["src/b.ts"]))

    def test_rebaseline_refuses_without_a_baseline_or_with_an_unknown_commit(self):
        self.assertEqual(run(CHECK, "rebaseline", self.root, self.task, "HEAD").returncode, 2)
        cc.baseline(self.root, self.task)
        self.assertEqual(run(CHECK, "rebaseline", self.root, self.task, "no-such-commit").returncode, 2)

    def test_rebaseline_refuses_a_commit_that_is_not_an_ancestor_of_head(self):
        start = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "-b", "side")
        self.write("src/b.ts", "side work\n")
        side = self.commit("side")
        self.git("checkout", "-q", "-")
        cc.baseline(self.root, self.task)
        out = run(CHECK, "rebaseline", self.root, self.task, side)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("not an ancestor of HEAD", out.stdout)
        self.assertEqual(cc.load(self.task)["base"], start)

    def test_rebaseline_to_head_refuses_while_committed_task_changes_would_vanish(self):
        cc.baseline(self.root, self.task)
        start = self.git("rev-parse", "HEAD")
        self.write("src/a.ts", "task\n")
        self.commit("task work, never reviewed")
        out = run(CHECK, "rebaseline", self.root, self.task, "HEAD")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("src/a.ts", out.stdout)
        self.assertEqual(cc.load(self.task)["base"], start)
        self.assertTrue(any("src/a.ts" in p for p in cc.check(self.root, self.task)[0]))

    def test_a_reviewed_drop_still_needs_drop(self):
        # third audit, R5: a fenced example review line authorised an unnamed drop; now no review authorises one
        cc.baseline(self.root, self.task)
        start = self.git("rev-parse", "HEAD")
        self.write("src/a.ts", "task\n")
        sid = cc.snapshot(self.root, self.task, ["src/a.ts"])
        for findings in (f"```\n- Review {sid}: reviewer-1 (independent) passed: an example\n```\n",
                         f"- Review {sid}: reviewer-1 (independent) passed: T1\n"):
            (self.task / "FINDINGS.md").write_text(findings, encoding="utf-8")
            self.commit("task work")
            out = run(CHECK, "rebaseline", self.root, self.task, "HEAD")
            self.assertEqual(out.returncode, 1, out.stdout)
            self.assertIn("src/a.ts", out.stdout)
            self.assertIn("--drop", out.stdout)
            self.assertEqual(cc.load(self.task)["base"], start)
        out = run(CHECK, "rebaseline", self.root, self.task, "HEAD", "--drop", "src/a.ts")
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertEqual(cc.load(self.task)["base"], self.git("rev-parse", "HEAD"))

    def test_a_restored_dirty_file_refuses_until_named(self):
        self.write("src/b.ts", "the owner's edit\n")
        cc.baseline(self.root, self.task)
        self.git("checkout", "--", "src/b.ts")  # the task brings it back to the base's bytes
        self.assertTrue(any("src/b.ts" in p for p in cc.check(self.root, self.task)[0]))
        out = run(CHECK, "rebaseline", self.root, self.task, "HEAD")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("src/b.ts", out.stdout)
        self.assertIn("src/b.ts", cc.load(self.task)["dirty"])
        self.assertTrue(any("src/b.ts" in p for p in cc.check(self.root, self.task)[0]))

    def test_an_owner_edit_in_the_main_checkout_clean_in_the_worktree_drops_when_named(self):
        # final Claude audit: a dirty path equal to the new base's bytes counted under both bases, so check stayed red
        self.write("src/b.ts", "the owner's unrelated edit\n")
        cc.baseline(self.root, self.task)
        worktree = self.root.parent / (self.root.name + "-wt")
        self.git("worktree", "add", "-q", "-b", "task/t", str(worktree))
        self.addCleanup(subprocess.run, ["git", "-C", str(self.root), "worktree", "remove", "--force", str(worktree)],
                        capture_output=True)
        task = worktree / "docs/plans/2026-11-28-t"
        task.mkdir(parents=True)
        (task / cc.RECORD).write_bytes((self.task / cc.RECORD).read_bytes())
        (worktree / "src/a.ts").write_text("task\n", encoding="utf-8")
        sid = cc.snapshot(worktree, task, ["src/a.ts"])
        (task / "FINDINGS.md").write_text(f"- Review {sid}: reviewer-1 (independent) passed: T1\n", encoding="utf-8")
        self.assertEqual(cc.check(worktree, task)[0], ["src/b.ts: changed by this task and never reviewed"])
        out = run(CHECK, "rebaseline", worktree, task, "HEAD")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("src/b.ts", out.stdout)
        self.assertNotIn("src/a.ts", out.stdout)
        out = run(CHECK, "rebaseline", worktree, task, "HEAD", "--drop", "src/b.ts")
        self.assertEqual(out.returncode, 0, out.stdout)
        data = cc.load(task)
        self.assertNotIn("src/b.ts", data["dirty"])
        self.assertEqual(data["rebased"][-1]["dropped"], ["src/b.ts"])
        self.assertEqual(cc.check(worktree, task)[0], [])


class TickReasons(unittest.TestCase):
    """R6: a zero count is not an incomplete result, and a refusal quotes the word and its line."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def todo(self, verification):
        path = self.dir / "TODO.md"
        path.write_text(f"# TODO\n\n## T1 — build it\nStatus: implemented\nVerification: {verification}\n"
                        "Evidence: V1\n", encoding="utf-8")
        return path

    def test_a_zero_count_ticks(self):
        out = run(RECORD, "tick", self.todo("15 passed, 0 failed"), "T1", "FINDINGS V1")
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertEqual(run(RECORD, "tick", self.todo("passed"), "T1", "V2: 0 failed").returncode, 0)

    def test_failures_still_refuse_and_the_message_names_the_word_and_line(self):
        out = run(RECORD, "tick", self.todo("failed: the login test"), "T1", "FINDINGS V1")
        self.assertEqual(out.returncode, 1)
        self.assertIn('"failed"', out.stdout)
        self.assertIn("line 5", out.stdout)
        self.assertIn("Verification: failed: the login test", out.stdout)
        out = run(RECORD, "tick", self.todo("passed"), "T1", "V1 pending")
        self.assertEqual(out.returncode, 1)
        self.assertIn('"pending"', out.stdout)
        for value in ("test case 0 failed: login", "2.0 failed", "0 failed with exit code 1"):
            out = run(RECORD, "tick", self.todo(value), "T1", "FINDINGS V1")
            self.assertEqual(out.returncode, 1, value)
            self.assertIn('"failed"', out.stdout)

    def test_each_result_field_is_read_on_its_own(self):
        self.assertEqual(run(RECORD, "tick", self.todo("0 failed"), "T1", "FINDINGS V1").returncode, 0)

    def test_a_nonzero_count_is_still_incomplete(self):
        for value in ("10 failed", "3 failed", "failed: x", "0 passed, 2 failed", "2.0 failed", "1,0 failed",
                      "test case 0 failed: login", "case 0 failed", "0 failed: login", "0 failed, 1 failed",
                      "0 failed with exit code 1", "0 failed and 2 errors", "0 failed.login", "0 failed,x",
                      "0 failed-ish", "(0 failed) failed"):
            self.assertTrue(tr.incomplete_word(value), value)
        for value in ("0 failed", "15 passed, 0 failed", "passed (0 failed)", "15 passed, 0 failed.",
                      "0 failed; 3 skipped", "15 passed, 0 failed, 2 skipped", "0 failed. Exit code 0",
                      "(0 failed) and 15 passed"):
            self.assertFalse(tr.incomplete_word(value), value)


class AppendNumbers(unittest.TestCase):
    """R11: `append` turns V? and S? at the start of a bullet into the next free number, under the file lock."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.findings = Path(tmp.name) / "FINDINGS.md"

    def test_placeholders_get_the_next_numbers(self):
        self.findings.write_text("# F\n\n- V1 — first\n- V7: seventh\n  - V3: nested\n- S2 review\n", encoding="utf-8")
        out = run(RECORD, "append", self.findings, "-",
                  stdin="- V? new\n- V?: newer\n- **S?** spar\n- text with V? stays\nV? not a bullet\n")
        self.assertEqual(out.returncode, 0, out.stdout)
        text = self.findings.read_text(encoding="utf-8")
        for line in ("- V8 new", "- V9: newer", "- **S3** spar", "- text with V? stays", "V? not a bullet"):
            self.assertIn(line + "\n", text)
        self.assertIn("V8, V9, S3", out.stdout)

    def test_a_file_without_numbers_starts_at_one(self):
        self.findings.write_text("# F\n", encoding="utf-8")
        self.assertEqual(run(RECORD, "append", self.findings, "-", stdin="- V? first\n").returncode, 0)
        self.assertIn("- V1 first\n", self.findings.read_text(encoding="utf-8"))

    def test_new_numbers_placeholders_too(self):
        self.assertEqual(run(RECORD, "new", self.findings, "-", stdin="# F\n\n- V? one\n- V? two\n").returncode, 0)
        self.assertEqual(self.findings.read_text(encoding="utf-8"), "# F\n\n- V1 one\n- V2 two\n")

    def test_explicit_ids_of_the_same_append_are_reserved_first(self):
        self.findings.write_text("# F\n\n- V1: one\n", encoding="utf-8")
        out = run(RECORD, "append", self.findings, "-", stdin="- V?: placeholder\n- V2: given by hand\n")
        self.assertEqual(out.returncode, 0, out.stdout)
        text = self.findings.read_text(encoding="utf-8")
        self.assertEqual(text.count("- V2"), 1, text)
        self.assertIn("- V3: placeholder\n", text)

    def test_a_fence_leaves_every_placeholder_as_written(self):
        # final audits: with a code fence in the text, nothing is numbered and one line says so
        self.findings.write_text("# F\n\n- V1: one\n", encoding="utf-8")
        text = "- V?: real\n\n- ```text\n  - V?: an example\n  ```\n- S?: real\n"
        out = run(RECORD, "append", self.findings, "-", stdin=text)
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertTrue(self.findings.read_text(encoding="utf-8").endswith(text), out.stdout)
        self.assertIn("code fence", out.stdout)
        self.assertNotIn("numbered", out.stdout)

    def test_text_without_placeholders_is_unchanged(self):
        self.findings.write_text("# F\n\n- V2: x\n", encoding="utf-8")
        self.assertEqual(run(RECORD, "append", self.findings, "-", stdin="- V5: given by hand\n").returncode, 0)
        self.assertTrue(self.findings.read_text(encoding="utf-8").endswith("- V5: given by hand\n"))


if __name__ == "__main__":
    unittest.main()
