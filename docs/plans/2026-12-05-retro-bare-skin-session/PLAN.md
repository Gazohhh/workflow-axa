# Retro fixes from the bare-skin WhatsApp session (2026-12-05)

## Current checkpoint
- Updated / phase: 2026-12-05; implementing
- Recipe: bug; Compatibility (offers already shown keep their exact text; the hook's approval checks stay as they are) — four observed failures from one session, each reproduced or traced to its first wrong step; scope: the task; classification question: not asked (the request states the outcome and asks for fixes)
- Rules: READY — AGENTS.md (this repo) plus the installed rule-maker library; hook and skill changes are developed and tested in this worktree only
- Agreement (gate one): agreed (agreement 1, 2026-12-05, DECISIONS D1; Q1 answered a, D2)
- Offer: #1 approved from summary by the owner 2026-12-05 (DECISIONS D4)
- Implementation: in progress (git status at start: only this task's records untracked; review baseline in completion.json)
- Verification / owner acceptance: not run
- Blockers: none
- Changed files: none
- Next safe action: 2.15.0 released (FINDINGS V16). Waiting on the owner: pull the main checkout to 2.15.0 (E16); then the agent runs the Claude plugin update and the installed hook check. E13's wider junction requests are not taken.

## Working context
- Owner: the user. Repository workflow-axa, worktree C:\Users\Cem\.t3\worktrees\workflow-axa\retro-bare-skin-whatsap-fa5429a3e42f2ee9, branch retro/bare-skin-whatsapp-friction at 2ee64a6, clean at start.
- The live hooks load from D:\workflow-axa; nothing here touches it. Commit, push and any sync into D:\workflow-axa need the owner's explicit OK.
- Test output: unittest temp folders only; scratch reproductions in the session scratchpad, removed when the task closes.

## Goal and acceptance
Remove four friction points the bare-skin session hit, each with a regression test built from that session's real text.

## Agreement
Agreement 1 (proposed 2026-12-05; source: the owner's request and FINDINGS E1–E12).

- R1 (item 1): a ticket whose Status is a documented state, written as `Implemented — verification pending` (any dash, any capital), is read as that state. `record.py tick` accepts it when its Verification and Evidence are complete and it has no human check without an Owner acceptance; `open_items.py` lists it under its own label "IMPLEMENTED, VERIFICATION PENDING" instead of "IN PROGRESS". Words after the state name (for example "verified, human check pending") still count.
- R2 (item 2): when `record.py append` or `new` adds a review line to a task's FINDINGS.md and that task has a completion.json, it prints a warning (and still writes) when the line's S-ID has no snapshot, or when the line isn't in the form `completion_check.py check` reads. The warning says to snapshot now only if no file changed since the review started, otherwise to snapshot and review again. workflow-execute step 6 says the snapshot comes before the reviewer starts and its S-ID goes into the brief.
- R3 (item 3): `record.py offer extend <task> <id> <additions.json>` makes a revision from the current offer plus added paths, operations, delegable paths and operations, exclusions, conditions and checks, and one sentence of added behaviour; nothing else needs rewriting. When the earlier offer delegated all its files, added paths are delegable too. `offer revise` without a `delegable_paths` (or `delegable_operations`) key keeps the earlier offer's ones that the new paths still cover and says so; an explicit `[]` drops them. New offers use presentation format 5: "Delegable files: all allowed files" when they equal the allowed files, and per Q1. A revision still needs a verified presentation and the owner's answer; offers already shown keep their exact format 4 text.
- R4 (item 4): the command hook no longer treats a closed brace without a comma ({lang}) as a wildcard. Both worktree refusals name the repository's other worktrees with their branch, and say which are merged into the main branch or whose folder is gone, so the agent can suggest removing them. Narrowed by the owner's Q2 answer (DECISIONS D5): sed scripts and grep or rg patterns get no exemption; the path scan reads them as before.
- Stays the same: what the hook allows or refuses for real paths and real wildcards; offer hashes and approvals of existing offers; completion_check's rules; no version bump or release records.
- Not included: commit, push, install or sync into D:\workflow-axa; removing worktrees in bare-skin.
- Acceptance: A1 the exact R1/T1 ticket text ticks and lists correctly (test); A2 appending the session's review line without a snapshot prints the warning (test); A3 `offer extend` adds one path to an offer with delegable paths and the presentation shows the change and "all allowed files" (test), existing offer tests pass unchanged; A4 the session's sed command is allowed in a fixture repository with a nested worktree, a real `*/` wildcard into it is still refused, and the refusal names the worktree (test); the package validators and the full test suite pass.
- Assumptions the owner can reject: item 2 uses the record.py warning, not a new hook (FINDINGS decision check); "merged" means the worktree's commit is an ancestor of the main worktree's HEAD.
