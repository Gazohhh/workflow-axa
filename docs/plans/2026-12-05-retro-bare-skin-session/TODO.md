# TODO

## Overview

| Ticket | What needs to happen | Status | Dependencies |
|---|---|---|---|
| R1/T1 | Documented ticket states parse as written | Verified | none |
| R2/T2 | Warn when a review line has no snapshot | Verified | none |
| R3/T3 | Append-style offer revision and shorter presentation | Verified | none |
| R4/T4 | Fewer false worktree refusals, and refusals that name the worktrees | Verified | none |
| T5 | Check the documents against the built code | Verified | T1, T2, T3, T4 |

## Tickets

### R1/T1 — Documented ticket states parse as written
Status: Verified

What needs to happen: `Status: Implemented — verification pending` (any dash, any capital) is read as that documented state, not as incomplete verification; `open_items.py` lists it under its own label.

What should work:
- The bare-skin R1/T1 ticket text (Verification: passed, Evidence: V1, V4, no human check) ticks with `record.py tick TODO.md R1/T1 "V1, V4"`, and its overview row becomes Verified.
- `open_items.py --task` lists it as "IMPLEMENTED, VERIFICATION PENDING", not "IN PROGRESS".
- A ticket with `Status: Implemented — verification pending` and `Verification: passed (automated); human check pending` still refuses, quoting "pending" on the Verification line.
- `Status: verified, human check pending` still counts as incomplete.

Technical details:
- May change: `skills/workflow/scripts/ticket_records.py` (strip the leading documented state name before the incomplete-word scan of the Status value; an `implemented` category), `skills/workflow/scripts/open_items.py` (label), `skills/workflow/TASK-FOLDER.md` only if a sentence about these labels needs it.
- Test seam: `record.py tick` and `open_items.py --task` as commands on a temp copy of the real ticket text. Misses: nothing else reads the category except open_items. TDD: yes.

Documents: `tests/README.md` (new test file).

How to verify:
- `python -X utf8 -m unittest tests.test_retro_bare_skin_fixes` in the worktree: the T1 cases pass (red first).
- `python -X utf8 -m unittest tests.test_open_items tests.test_record tests.test_retro_frigate_fixes tests.test_rc3_reliability`: pass.

Verification: passed (automated, red first)

References:
- Supports: R1, A1
- Depends on: none
- Rules: AGENTS.md (tests/ owns fixtures; reproduce first)
- Evidence: E1, E2, E3, V1, V2, V7, Review S9; Review S9; see ticket Evidence

### R2/T2 — Warn when a review line has no snapshot
Status: Verified

What needs to happen: `record.py append` and `new` print a warning, and still write, when added text to a task's FINDINGS.md records a review (`- Review S<n>`) and the task folder has a completion.json in which that S-ID has no snapshot, or the line is not in the form `completion_check.py check` reads. workflow-execute step 6 says the snapshot is taken before the reviewer starts and its S-ID goes into the brief.

What should work:
- Appending the bare-skin line `- Review S1 (fresh subagent, whole diff, both axes in one pass, 2026-12-05): ...` to a task with a baseline and no snapshots prints a warning naming S1, the snapshot command, and the readable form; the text is written.
- Appending `- Review S1: subagent (independent) passed: whole diff` when S1 exists prints no warning.
- No completion.json, or not FINDINGS.md: no warning.

Technical details:
- May change: `skills/workflow/scripts/record.py`, `skills/workflow-execute/SKILL.md` (step 6, one sentence). Must not change: `completion_check.py` rules.
- Test seam: `record.py append`/`new` as commands on a temp task folder. TDD: yes.

Documents: `skills/workflow-execute/SKILL.md` step 6; `tests/README.md`.

How to verify:
- `python -X utf8 -m unittest tests.test_retro_bare_skin_fixes`: the T2 cases pass (red first).
- `python -X utf8 -m unittest tests.test_record tests.test_record_safety tests.test_record_context tests.test_completion_check`: pass.

Verification: passed (automated, red first)

References:
- Supports: R2, A2
- Depends on: none
- Evidence: E4, E5, E6, V1, V2, V4, V7, Review S9; Review S9; see ticket Evidence

### R3/T3 — Append-style offer revision and shorter presentation
Status: Verified

What needs to happen: `record.py offer extend <task> <id> <additions.json | ->` makes a revision of the current offer with added list entries and one sentence of added behaviour. `offer revise` keeps the earlier delegable paths and operations when its input leaves those keys out. New offers use presentation format 5: a "Changed since offer #N" section first for a revision, and "all allowed files" when the delegable files equal the allowed files.

What should work:
- `extend` with `{"behaviour": "Also adds a WhatsApp icon to the footer.", "paths": ["src/components/layout/SiteFooter.tsx"]}` on an offer whose delegable paths equal its paths gives a new offer with the path added to both lists, the behaviour joined, the old offer superseded; unknown keys, an empty addition, or additions already present refuse.
- `revise` without `delegable_paths` keeps the earlier ones the new paths still cover and prints which; `"delegable_paths": []` drops them.
- Format 5 presentation of that revision opens with "Changed since offer #N" listing only the added entries, then the whole offer as before; "Delegable files" shows "All allowed files." when equal. Format 1 to 4 offers render byte for byte as today.
- The hook still approves a format 5 offer only through its presented question and the owner's answer (existing approval tests pass with the new format).

Technical details:
- May change: `skills/workflow/scripts/offers.py`, `skills/workflow/scripts/record.py` (help text only), `skills/workflow-specify/SKILL.md` ("Revisions"), `skills/resume/SKILL.md` only if its `offer revise` mention needs `extend`, `tests/test_owner_questions.py` (new offers are format 5), `tests/test_offers.py`, `tests/test_approval_hook.py` (only if a format 5 approval case is needed). Must not change: `hooks/approval.py` validation, offer hashes.
- Test seam: `offers.py` functions and `record.py offer` commands; the hook's `shown()`/`validated()` through the existing approval test helpers. TDD: yes.

Documents: `skills/workflow-specify/SKILL.md` "Revisions"; `docs/RULE-CONTRACTS.md` only if its C-OFFER text names revise's inputs.

How to verify:
- `python -X utf8 -m unittest tests.test_retro_bare_skin_fixes`: the T3 cases pass (red first).
- `python -X utf8 -m unittest tests.test_offers tests.test_owner_questions tests.test_approval_hook tests.test_cutover`: pass.

Verification: passed (automated, red first)

References:
- Supports: R3, A3
- Depends on: none
- Rules: AGENTS.md (keep approval evidence bound to the owner's decision; never weaken checks)
- Evidence: E7, E8, E9, V1, V2, V7, Review S9; Review S9; see ticket Evidence

### R4/T4 — Fewer false worktree refusals, and refusals that name the worktrees
Status: Verified

What needs to happen: in `hooks/approval.py`, a brace without a comma is not a wildcard; both worktree refusals name the other worktrees with branch, merged or missing, and any linked folder (to be removed as a link first). Narrowed by DECISIONS D5: sed scripts and grep or rg patterns get no exemption (the sed bullet below is superseded).

What should work:
- In a fixture repository with a linked worktree under `.claude/worktrees/`, the bare-skin command `sed -i 's/links={business.socialLinks} lang={lang}/links={business.iconLinks} lang={lang}/' src/a.tsx` is not refused for another worktree.
- `rm -rf */links`-style real wildcards that reach the nested worktree, `sed -i '...' ../other/file`, and a sed script `s/a/b/w /path/in/other/tree` are still refused.
- The "known only while it runs" and wildcard refusals list each other worktree as `<path> (branch <name>[, merged into <main branch>][, folder missing])` and suggest `git worktree remove` for stale ones.

Technical details:
- May change: `hooks/approval.py` (`wildcard_reaches`, the path-word scan in `another_worktree`, the two messages, a small helper that describes worktrees), `tests/test_approval_hook.py` or the new test file. Must not change: hooks.json, other refusals.
- Hook candidate developed in this worktree only (AGENTS.md); the live D:\workflow-axa copy is untouched.
- Test seam: `approval.py` run as the hook on a JSON event, as the existing hook tests do, against a temp git repository with a linked worktree. TDD: yes. `tests/test_hook_speed.py` must stay green.

Documents: `docs/ARCHITECTURE.md` only if it describes these worktree checks.

How to verify:
- `python -X utf8 -m unittest tests.test_retro_bare_skin_fixes`: the T4 cases pass (red first).
- `python -X utf8 -m unittest tests.test_approval_hook tests.test_hook_speed tests.test_gate_regressions tests.test_session_failures`: pass.

Verification: passed (automated, red first)

References:
- Supports: R4, A4
- Depends on: none
- Evidence: E10, E11, E12, E13, V8, V9, V10, V11, V12, Review S9; Review S9; see ticket Evidence

### T5 — Check the documents against the built code
Status: Verified

What needs to happen: read every document the tickets changed or name (script help texts, workflow-execute, workflow-specify, tests/README.md) against the code; run the package validator and the full suite.

How to verify:
- `python -X utf8 -I tools/validate.py`: PASS.
- `python -X utf8 -m unittest discover -s tests -p "test_*.py"`: OK, or each failure shown to exist on 2ee64a6 too.

Verification: passed (automated)

References:
- Supports: A1–A4
- Depends on: T1, T2, T3, T4
- Evidence: V13
