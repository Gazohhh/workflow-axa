"""Fixes R1 to R4 of docs/plans/2026-12-05-retro-bare-skin-session, each tested with the bare-skin session's real text:
a documented "Implemented — verification pending" Status ticks and lists correctly, a review line without a snapshot
is flagged when it is written, an offer can be extended without rewriting it, and the command hook neither reads a
comma-less brace as a wildcard nor refuses without naming the other worktrees."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_approval_hook import ApprovalHookCase, Rows, git

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "skills/workflow/scripts/record.py"
OPEN_ITEMS = ROOT / "skills/workflow/scripts/open_items.py"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


cc = load("completion_check_bare_skin", ROOT / "skills/workflow-deliver/scripts/completion_check.py")
offers = sys.modules["workflow_axa_offers"]


def run(script, *args, stdin=None):
    return subprocess.run([sys.executable, "-X", "utf8", "-I", str(script), *map(str, args)],
                          input=stdin, capture_output=True, text=True, encoding="utf-8")


OVERVIEW = """# Tickets

## Overview

| Ticket | What needs to happen | Status | Dependencies |
|---|---|---|---|
| R1/T1 | The owner enters a WhatsApp number and turns the button on or off on Instellingen > Algemeen | Implemented — verification pending | none |
| R2/T2 | Visitors see a green WhatsApp button at the bottom right of the site pages that opens a chat | Implemented — verification pending (human check) | none |

## Tickets

"""

# d:\bare-skin\docs\plans\2026-12-05-whatsapp-button\TODO.md, R1/T1 as the session wrote it (the long prose trimmed).
TICKET_1 = """### R1/T1 — Owner sets the WhatsApp number and the on/off switch
Status: Implemented — verification pending

What needs to happen: Add two columns to `business_settings` with a generated migration.

What should work:
- Switch off, or no number: `whatsappHref` is "".

Technical details:
- Test seam: `mapBusinessRow()` and the zod business schema (unit). TDD: yes.

Documents: `docs/ARCHITECTURE.md` business-settings lines if they list the columns.

How to verify:
- `npx vitest run src/server/settings src/server/admin/settings src/app/(admin)/admin/instellingen src/components/admin/settings` in d:\\bare-skin: all pass.
- `npm run test:integration -- settings` (test database only): passes.

Verification: passed

References:
- Supports: R1, A1, A2
- Depends on: none
- Evidence: V1, V4
"""

TICKET_2 = """
### R2/T2 — Visitors see the floating WhatsApp button
Status: Implemented — verification pending

How to verify:
- `npx vitest run src/components/layout`: passes.
- Human check: after delivery, on a phone width and a desktop width, the button sits bottom right, above the booking bar on phones, and opens WhatsApp.

Verification: passed (automated); human check pending

References:
- Evidence: V2
"""


class DocumentedStatus(unittest.TestCase):
    """R1: "Implemented — verification pending" is a listed state, not an incomplete result."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.task = Path(tmp.name) / "2026-12-05-whatsapp-button"
        self.task.mkdir()
        self.todo = self.task / "TODO.md"

    def write(self, text):
        self.todo.write_text(text, encoding="utf-8", newline="")

    def test_the_session_ticket_ticks_and_its_overview_row_follows(self):
        self.write(OVERVIEW + TICKET_1 + TICKET_2)
        done = run(RECORD, "tick", self.todo, "R1/T1", "V1, V4")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = self.todo.read_text(encoding="utf-8")
        self.assertIn("### R1/T1 — Owner sets the WhatsApp number and the on/off switch\nStatus: Verified\n", text)
        self.assertIn("Instellingen > Algemeen | Verified | none |", text)

    def test_every_dash_and_capital_reads_the_same(self):
        for status in ("Implemented — verification pending", "implemented – verification pending",
                       "Implemented - verification pending", "IMPLEMENTED -- Verification Pending"):
            with self.subTest(status=status):
                self.write(TICKET_1.replace("Implemented — verification pending", status))
                done = run(RECORD, "tick", self.todo, "R1/T1", "V1, V4")
                self.assertEqual(done.returncode, 0, done.stdout)

    def test_open_items_names_the_state_instead_of_in_progress(self):
        self.write(OVERVIEW + TICKET_1 + TICKET_2)
        done = run(OPEN_ITEMS, "--task", self.task)
        self.assertIn("- IMPLEMENTED, VERIFICATION PENDING: R1/T1 — Owner sets the WhatsApp number", done.stdout)
        self.assertIn("- IMPLEMENTED, VERIFICATION PENDING: R2/T2 — Visitors see the floating WhatsApp button",
                      done.stdout)
        self.assertNotIn("IN PROGRESS", done.stdout)

    def test_an_outstanding_human_check_still_refuses_and_names_its_line(self):
        self.write(OVERVIEW + TICKET_1 + TICKET_2)
        done = run(RECORD, "tick", self.todo, "R2/T2", "V2")
        self.assertEqual(done.returncode, 1)
        self.assertIn('"pending" on line ', done.stdout)
        self.assertIn("Verification: passed (automated); human check pending", done.stdout)

    def test_a_ticked_checkbox_with_this_status_is_not_verified(self):
        self.write("- [x] T1 Build the thing\nStatus: Implemented — verification pending\nVerification: passed\n"
                   "Evidence: V1\n")
        done = run(OPEN_ITEMS, "--task", self.task)
        self.assertIn("0 recorded verified", done.stdout)
        self.assertIn("TICKED, NO EVIDENCE OR INCOMPLETE VERIFICATION: T1", done.stdout)

    def test_words_after_the_state_name_still_count(self):
        for status in ("Implemented — verification pending; blocked by the device lab",
                       "Implemented — verification pending, test run failed"):
            with self.subTest(status=status):
                self.write(TICKET_1.replace("Implemented — verification pending", status))
                self.assertEqual(run(RECORD, "tick", self.todo, "R1/T1", "V1, V4").returncode, 1)


class ReviewWithoutSnapshot(unittest.TestCase):
    """R2: a review line written while its S-ID has no snapshot is flagged at once, while the bytes still match."""

    LINE = ("- Review S1 (fresh subagent, whole diff, both axes in one pass, 2026-12-05): Spec findings (medium) 1: "
            "with the switch on, `/binnenkort` shows the WhatsApp icon.\n")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "-C", str(self.root), "init", "-q"], check=True)
        (self.root / "src").mkdir()
        (self.root / "src/a.ts").write_text("one\n", encoding="utf-8")
        self.task = self.root / "docs/plans/2026-12-05-whatsapp-button"
        self.task.mkdir(parents=True)
        self.findings = self.task / "FINDINGS.md"
        self.findings.write_text("# Findings\n", encoding="utf-8", newline="")
        for args in (("add", "-A"), ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "s")):
            subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

    def baseline(self):
        cc.baseline(self.root, self.task)
        (self.root / "src/a.ts").write_text("two\n", encoding="utf-8")

    def test_the_session_line_without_a_snapshot_is_flagged_and_still_written(self):
        self.baseline()
        done = run(RECORD, "append", self.findings, "-", stdin=self.LINE)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("S1 has no snapshot", done.stdout)
        self.assertIn('completion_check.py" snapshot <project-root>', done.stdout)
        self.assertIn("- Review S<n>: <reviewer> (independent|self) passed|failed|pending: <scope>", done.stdout)
        self.assertIn("Review S1 (fresh subagent", self.findings.read_text(encoding="utf-8"))

    def test_new_flags_it_too(self):
        self.baseline()
        self.findings.unlink()
        done = run(RECORD, "new", self.findings, "-", stdin="# Findings\n\n" + self.LINE)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("S1 has no snapshot", done.stdout)

    def test_a_snapshotted_review_in_the_readable_form_passes_quietly(self):
        self.baseline()
        self.assertEqual(cc.snapshot(self.root, self.task, ["src/a.ts"]), "S1")
        done = run(RECORD, "append", self.findings, "-",
                   stdin="- Review S1: subagent a1 (independent) passed: whole diff\n")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertNotIn("snapshot", done.stdout)
        self.assertNotIn("Review S<n>", done.stdout)

    def test_a_snapshotted_review_in_another_form_is_flagged_for_its_form(self):
        self.baseline()
        cc.snapshot(self.root, self.task, ["src/a.ts"])
        done = run(RECORD, "append", self.findings, "-", stdin=self.LINE)
        self.assertNotIn("has no snapshot", done.stdout)
        self.assertIn("- Review S<n>: <reviewer> (independent|self) passed|failed|pending: <scope>", done.stdout)

    def test_no_review_baseline_means_no_note(self):
        done = run(RECORD, "append", self.findings, "-", stdin=self.LINE)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertNotIn("snapshot", done.stdout)


BASE = {"behaviour": "Show a floating WhatsApp button", "paths": ["src/a.ts", "src/b.ts"],
        "delegable_paths": ["src/a.ts", "src/b.ts"], "checks": ["npm test"]}


class OfferExtension(unittest.TestCase):
    """R3: a small addition is an extension of the offer, and the presentation shows the change first."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.task = Path(tmp.name) / "2026-12-05-whatsapp-button"
        self.task.mkdir()

    def extend(self, offer_id, additions):
        source = self.task / "additions.json"
        source.write_text(json.dumps(additions), encoding="utf-8")
        return run(RECORD, "offer", "extend", self.task, offer_id, source)

    def test_extend_adds_a_path_keeps_delegation_and_supersedes_the_old_offer(self):
        first = offers.create(self.task, BASE)
        done = self.extend(first["id"], {"behaviour": "Also adds a WhatsApp icon to the footer.",
                                         "paths": ["src/components/layout/SiteFooter.tsx"]})
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("offer #1 superseded by #2", done.stdout)
        second = offers.load(self.task, 2)
        canon = second["canonical"]
        self.assertEqual(canon["paths"], ["src/a.ts", "src/b.ts", "src/components/layout/SiteFooter.tsx"])
        self.assertEqual(canon["delegable_paths"], canon["paths"])
        self.assertEqual(canon["checks"], ["npm test"])
        self.assertEqual(canon["behaviour"],
                         "Show a floating WhatsApp button Added: Also adds a WhatsApp icon to the footer.")
        self.assertEqual(offers.load(self.task, 1)["state"], "superseded")

    def test_added_paths_are_not_delegable_when_the_offer_delegated_only_some_files(self):
        offers.create(self.task, dict(BASE, delegable_paths=["src/a.ts"]))
        self.assertEqual(self.extend(1, {"behaviour": "Also the footer.", "paths": ["src/c.ts"]}).returncode, 0)
        self.assertEqual(offers.load(self.task, 2)["canonical"]["delegable_paths"], ["src/a.ts"])

    def test_extend_refuses_what_adds_nothing_or_is_not_an_addition(self):
        offers.create(self.task, BASE)
        for additions, words in (({"behaviour": "x"}, "add nothing"),
                                 ({"behaviour": "x", "paths": ["src/a.ts"]}, "add nothing"),
                                 ({"paths": ["src/c.ts"]}, "behaviour"),
                                 ({"behaviour": "x", "parent": 3}, "unknown"),
                                 ({"behaviour": "x", "paths": ["../c.ts"]}, "root-relative")):
            with self.subTest(additions=additions):
                done = self.extend(1, additions)
                self.assertEqual(done.returncode, 1, done.stdout)
                self.assertIn(words, done.stdout)
        self.assertEqual([o["id"] for o in offers.all_offers(self.task)], [1])

    def test_revise_without_the_delegable_keys_keeps_them_and_says_so(self):
        offers.create(self.task, dict(BASE, delegable_operations=[], operations=["git commit"]))
        source = self.task / "revised.json"
        source.write_text(json.dumps({"behaviour": "Show the button", "paths": ["src/a.ts", "src/c.ts"]}),
                          encoding="utf-8")
        done = run(RECORD, "offer", "revise", self.task, 1, source)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("kept the delegable paths of offer #1: src/a.ts", done.stdout)
        self.assertEqual(offers.load(self.task, 2)["canonical"]["delegable_paths"], ["src/a.ts"])

    def test_revise_with_an_empty_delegable_list_drops_them(self):
        offers.create(self.task, BASE)
        source = self.task / "revised.json"
        source.write_text(json.dumps({"behaviour": "Show the button", "paths": ["src/a.ts"], "delegable_paths": []}),
                          encoding="utf-8")
        done = run(RECORD, "offer", "revise", self.task, 1, source)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertNotIn("kept the delegable", done.stdout)
        self.assertEqual(offers.load(self.task, 2)["canonical"]["delegable_paths"], [])

    def test_format_5_shows_the_change_first_and_all_allowed_files(self):
        self.assertEqual(offers.create(self.task, BASE)["presentation_format"], 5)
        self.extend(1, {"behaviour": "Also the footer.", "paths": ["src/c.ts"], "checks": ["npx playwright test"]})
        text = offers.presentation(offers.load(self.task, 2), self.task)
        changed = text.index("### Changed since offer #1")
        self.assertLess(changed, text.index("### What will change"))
        self.assertIn("- Files allowed to change, added: `src/c.ts`", text)
        self.assertIn("- Required checks, added: npx playwright test", text)
        self.assertIn("- What will change: reworded", text)
        self.assertIn("### Delegable files\n\n- All allowed files.\n", text)
        self.assertEqual(text.count("`src/a.ts`"), 1)

    def test_a_first_offer_has_no_change_section(self):
        offers.create(self.task, BASE)
        self.assertNotIn("Changed since", offers.presentation(offers.load(self.task, 1), self.task))

    def test_format_4_offers_keep_their_text(self):
        created = offers.create(self.task, BASE)
        older = dict(created, presentation_format=4)
        text = offers.presentation(older, self.task)
        self.assertIn("### Delegable files\n\n- `src/a.ts`\n- `src/b.ts`\n", text)
        self.assertNotIn("All allowed files", text)


class ExtendedOfferApproval(ApprovalHookCase):
    """R3: an extended offer is approved only by its own presentation and the owner's answer."""

    def extension(self):
        current = offers.create(self.folder, {"behaviour": "Round VAT per line", "paths": ["src/vat.ts"]})
        return offers.extend(self.folder, current["id"], {"behaviour": "Also the rates.", "paths": ["src/rates.ts"]})

    def added_edit(self):
        return {"file_path": str(self.repo / "src/rates.ts"), "old_string": "a", "new_string": "b"}

    def test_the_extension_presented_and_answered_covers_the_added_path(self):
        rows = self.presented(offer=self.extension())
        rows.owner("yes")
        self.allowed(rows, data=self.added_edit())

    def test_the_extension_unanswered_covers_nothing(self):
        rows = self.presented(offer=self.extension())
        self.denied(rows, data=self.added_edit())


SED = "sed -i 's/links={business.socialLinks} lang={lang}/links={business.iconLinks} lang={lang}/' src/vat.ts"


class StaleWorktrees(ApprovalHookCase):
    """R4: with a nested, merged worktree (bare-skin's .claude/worktrees), a comma-less brace such as `{lang}` is no
    longer a wildcard, and a refusal names the worktrees so the agent can suggest removing stale ones."""

    def setUp(self):
        super().setUp()
        (self.repo / ".git").rmdir()
        git(self.repo, "init", "-q")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "base")
        self.nested = self.repo / ".claude/worktrees/wf_38cd0850-c91-2"
        git(self.repo, "worktree", "add", "-q", "-b", "wf-old", str(self.nested))

    def approved(self):
        rows = self.presented()
        rows.owner("yes")
        return rows

    def test_the_session_sed_command_is_not_a_worktree_path(self):
        self.allowed(self.approved(), tool="Bash", data={"command": SED})

    def test_a_wildcard_in_sed_or_grep_text_still_refuses_and_names_the_worktree(self):
        for command in ("sed -i 's|*/links|x|' src/vat.ts", "grep -q '*/links' src/vat.ts || sed -i s/1/2/ src/vat.ts"):
            with self.subTest(command=command):
                self.denied(self.approved(), "wildcard that can reach another worktree", "branch wf-old",
                            "git worktree remove", tool="Bash", data={"command": command})

    def test_a_brace_without_a_comma_is_not_a_wildcard(self):
        self.allowed(self.approved(), tool="Bash", data={"command": "echo '{lang}/links' > src/vat.ts"})

    def test_real_wildcards_and_writing_sed_scripts_are_still_refused(self):
        nested = self.nested.relative_to(self.repo).as_posix()
        for command, words in (("rm -f */vat.ts", "wildcard that can reach another worktree"),
                               (f"rm -f {nested.rsplit('/', 1)[0]}/{{x,wf_38cd0850-c91-2}}/src/vat.ts",
                                "another worktree"),
                               (f"sed -i 's/1/2/w {nested}/src/vat.ts' src/vat.ts", "another worktree"),
                               (f"sed -i -e 's/1/2/' {nested}/src/vat.ts", "another worktree"),
                               (f"sed -i '1etouch {nested}/src/x' src/vat.ts", "another worktree"),
                               (f"sed -i 's|.*|touch {nested}/src/x|e;p' src/vat.ts", "another worktree"),
                               (f"sed -i '1{{s|.*|touch {nested}/src/x|e}}' src/vat.ts", "another worktree"),
                               (f"sed -i s/1/2/ src/vat.ts; grep -q '.'{nested[1:]}/src/x src/vat.ts; "
                                f"python -X utf8 tools/gen.py {nested}/src/x", ""),
                               (f"sed -i s/1/2/ src/vat.ts; grep a\\\"b src/vat.ts; python -X utf8 tools/gen.py "
                                f"{nested}/src/x; echo c\\\"d", ""),
                               (f"sed -i s/1/2/ src/vat.ts; grep a\\'b src/vat.ts; python -X utf8 tools/gen.py "
                                f"{nested}/src/x; echo c\\'d", ""),
                               (f"sed -i s/1/2/ src/vat.ts; python -X utf8 tools/gen.py "
                                f"{nested.rsplit('/', 1)[0]}/{{x,'wf_38cd0850-c91-2'}}/src/x", ""),
                               (f"sed -i s/1/2/ src/vat.ts; python -X utf8 tools/gen.py "
                                f"{nested.rsplit('/', 1)[0]}/{{x,\"wf_38cd0850-c91-2\"}}/src/x", ""),
                               (f"sed -i s/1/2/ src/vat.ts; python -X utf8 tools/gen.py "
                                f"{nested.rsplit('/', 1)[0]}/{{'x',wf_38cd0850-c91-2}}/src/x", ""),
                               *((f"sed -i s/1/2/ src/vat.ts; python -X utf8 tools/gen.py "
                                  f"{nested.rsplit('/', 1)[0]}/{item}/src/x", "")
                                 for item in ("{wf_38cd0850-c91-2,{a}}", "{wf_38cd0850-c91-2,x{a}}",
                                              "{{a},wf_38cd0850-c91-2}")),
                               (f"sed -i s/1/2/ src/vat.ts; grep #'\npython -X utf8 tools/gen.py {nested}/src/x\n"
                                "#' src/vat.ts", ""),
                               (f"sed -i s/1/2/ src/vat.ts; grep -e #\"\npython -X utf8 tools/gen.py {nested}/src/x\n"
                                "#\" src/vat.ts", ""),
                               (f"sed -i s/1/2/ src/vat.ts; grep 'a\nb' src/vat.ts; python -X utf8 tools/gen.py "
                                f"{nested}/src/x", "")):
            with self.subTest(command=command):
                self.denied(self.approved(), words, tool="Bash", data={"command": command})

    def test_refusals_name_the_other_worktrees(self):
        for command in ('p=$(printf "%s" x); echo cross > "$p"', "rm -f */vat.ts"):
            with self.subTest(command=command):
                reason = self.denied(self.approved(), tool="Bash", data={"command": command})
                # The real spelling (8.3 short names expanded), as Git lists the worktree.
                self.assertIn(Path(os.path.realpath(self.nested)).as_posix(), reason.replace("\\", "/"))
                self.assertIn("branch wf-old, merged into", reason)
                self.assertIn("git worktree remove", reason)

    def test_a_worktree_with_a_linked_node_modules_is_named_with_unlink_first(self):
        target = self.repo / "node_modules"
        target.mkdir()
        (target / "kept.txt").write_text("main checkout package", encoding="utf-8")
        link = self.nested / "node_modules"
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
        else:
            link.symlink_to(target, target_is_directory=True)
        reason = self.denied(self.approved(), tool="Bash", data={"command": 'p=$(printf x); echo y > "$p"'})
        self.assertIn("linked folders node_modules", reason)
        self.assertIn("without /s", reason)
        self.assertLess(reason.index("remove each linked folder as a link"), reason.index("`git worktree remove"))
        self.assertEqual((target / "kept.txt").read_text(encoding="utf-8"), "main checkout package")
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "rmdir", str(link)], check=True, capture_output=True)
        else:
            link.unlink()
        self.assertTrue((target / "kept.txt").is_file())

    @unittest.skipUnless(os.name == "nt", "Windows junctions")
    def test_a_junction_is_found_without_os_path_isjunction(self):
        hook = load("approval_linked_probe", ROOT / "hooks/approval.py")
        target, link = self.repo / "node_modules", self.nested / "node_modules"
        target.mkdir()
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
        saved = getattr(os.path, "isjunction", None)
        try:
            if saved:
                del os.path.isjunction
            self.assertEqual(hook.linked_children(self.nested), ["node_modules"])
        finally:
            if saved:
                os.path.isjunction = saved
            subprocess.run(["cmd", "/c", "rmdir", str(link)], check=True, capture_output=True)

    def test_without_linked_folders_the_unlink_step_is_not_mentioned(self):
        reason = self.denied(self.approved(), tool="Bash", data={"command": 'p=$(printf x); echo y > "$p"'})
        self.assertNotIn("linked folder", reason)

    def test_a_worktree_whose_folder_is_gone_is_named_as_such(self):
        import shutil
        shutil.rmtree(self.nested)
        reason = self.denied(self.approved(), tool="Bash", data={"command": 'p=$(printf x); echo y > "$p"'})
        self.assertIn("folder missing", reason)
        self.assertIn("git worktree prune", reason)


if __name__ == "__main__":
    unittest.main()
