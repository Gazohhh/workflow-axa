# Retro fixes from the Frigate cameras session (command-center, 2026-11-28)

## Current checkpoint
- Updated / phase: 2026-11-28; final fixes after the last GPT and Claude audits (FINDINGS V14)
- Agreement: the owner's retro answers, 2026-11-28 (below). No offer file; the owner's words are the scope.
- Commits: none. This repository's rules need the owner's explicit OK for a commit or push.
- Final state: FINDINGS V13 (the owner's decisions: R2 "Drop the hook (Recommended)", R5 "Name every dropped file (Recommended)"), with the last audit fixes in V14.
- Next safe action: the owner's review; commit only on the owner's OK.

## Owner request (verbatim, 2026-11-28)
"2 Fix here repo C:\Users\Cem\Documents\workflow-axa do your tests and let gpt audit it do not overly complex it" and "5. fix", "6. fix", "8. fix", "11. fix".

## What happened in the session, and the fix for each (keep each fix small)
- R2: offer approvals were not recorded. The hook records an approval only when the question's own text ends with the exact `record.py offer present <task> <id> --question` output; the agent asked with its own summary. The hook knew why (`approval.py` `decide()` sets `out.reason`) but nothing showed it in the session. Then `record.py offer approve` needed session, turn and presentation IDs the agent had to dig out of the transcript with a script.
  Superseded: (a) and (b) below were dropped by the owner's "Drop the hook (Recommended)" (FINDINGS V13); only (c) was built.
  Fix: (a) show the hook's reason to the agent right after an answer that did not approve an offer it can see; (b) let `offer approve` find its own IDs from the transcript (for example `--from-transcript`), verified exactly as the hook verifies them; (c) one plain sentence where the question is asked (workflow-specify) that the question's text is the `--question` output, unchanged.
- R5: `completion_check.py check` stays red after a task moves to a worktree branch: its baseline is the old checkout's commit, so it lists unrelated paths forever. Fix: a way to renew the baseline (for example `completion_check.py rebaseline`, or baseline from `git merge-base HEAD origin/main` on a `task/*` branch), keeping existing snapshots and reviews valid.
- R6: `record.py tick` refused a ticket because "15 passed, 0 failed" contains "failed" (`ticket_records.py` INCOMPLETE); the message did not say what matched. Fix: the BLOCKED message quotes the matched word and the line; and a count such as "0 failed" does not count as an incomplete result.
- R8: the task's documents were written in one ticket before the code existed and needed five review rounds for unbuilt work described as current. Fix (workflow-specify guidance): each ticket updates the documents for what it builds; a last ticket only checks them.
- R11: parallel builders overwrote each other's scratch files and clashed on FINDINGS V/S numbers (about five renumberings). Fix: `record.py append` can assign the next free V (and S, where used) number itself; workflow-execute's brief guidance names unique temp file names.
