---
name: workflow-execute
description: "Implement approved tickets, verify and review them, then deliver with evidence. Use only after implementation approval."
---

# Workflow execute

For an eligible lightweight edit, use one Work line and the Evidence section in PLAN. Keep its minimal offer, required reads and checks. Reuse an unchanged brief in the same context. After handoff, revision or changed inputs refresh affected context before acting.

Build the approved tickets until each is verified, then review the whole feature. Write progress updates and ticket summaries for a person (`../workflow/WRITING.md`).

Read RULES.md, TASK-FOLDER.md, WRITING.md and AUDIT.md from sibling `../workflow/` before the first ticket; other files there only when a step names your case. Stop if missing; never substitute another installed copy.

**Before you start**, check:

- rules cover the next ticket (`workflow/RULES.md`);
- the checkpoint names `Offer: #<id>` covering these tickets, and approval is verified from evidence, as `resume` requires: the offer's presentation, the owner's decision and any later stop, withdrawal or narrowing. The `Offer:` line alone is not authority; on a host without hooks, check that evidence yourself. An `Approval` line counts only for a legacy task. Agreement alone never allows code: go to `workflow-specify`;
- tickets have dependencies, acceptance, seams and scope (else `workflow-specify`);
- a missing optional specialist a ticket names (`workflow/SPECIALISTS.md`) blocks only that ticket;
- `git status` and diff are recorded (`workflow/TASK-FOLDER.md`);
- the review baseline exists: before the first change, once per task, run `python -X utf8 -I ../workflow-deliver/scripts/completion_check.py baseline <project-root> <task-folder>` (it writes `completion.json`, which the review check needs; it is not the PLAN test baseline). When the task moves to a worktree branch, run `completion_check.py rebaseline <project-root> <task-folder>` there once; it lists every path it would drop and refuses until each is named with `--drop <path>`; name a path only when it is not this task's work, else keep the base;
- UI tickets wait for their recorded `ui-design` authority; read `../ui-design/SKILL.md` step 4 before building one.

Reconfirm only missing authority, material changes or blockers.

**Todo list.** Copy the playbook's numbered steps (`workflow/flows/<playbook>.md`) and the approved tickets word for word into the host's todo list (TodoWrite or its equivalent); work from it and mark each item done as it finishes.

A lightweight edit runs one pass: build, its check, one review (step 6), then the short `workflow-deliver`.

**Briefs.** Every subagent brief starts with "The bar in this brief is the whole bar: add no check, gate or review round above it.", then gives what its step lists, pointing to files rather than copying them. A worker gets the ticket, acceptance, seams, allowed files, rules, FINDINGS documents, UI authority, output folder and starting `git status`. Temp files get unique names, such as the ticket ID in the name. A builder quotes the runner's verbatim summary line for every test count (for unittest, `Ran N tests … OK`) and gives a file:line for every claim about existing behaviour. Subagents return evidence; you write the records.

## Swarm execution

Schedule independent tickets automatically only when the approved offer displays a worker cap and delegates their files. No cap means no automatic launch, even on an older offer with delegated files. A claim reserves resources. It grants no permissions. Recheck the transcript before dispatch, on resume and before integration. Keep a single short edit local. When isolation, tools, evidence or authority are missing, use the authorized serial route or record the blocker.

1. For each eligible labelled TODO ticket, use `Depends on: none` or comma-separated ticket IDs, and one line such as `Swarm: {"files":["src/a.py"],"inputs":["schema.json"],"resources":["port:8000","db:local"],"checks":["unit tests"]}`. Include exact generated outputs, locks and snapshots in files. List all read dependencies as inputs and use consistent resource names for shared services, accounts, CPU-heavy jobs and contracts. Keep globs, unknown conflicts and work spanning separate workspaces serial. Only the coordinator writes shared records.
2. From the project root run `python -X utf8 -I <workflow>/scripts/swarm.py <task-folder> <offer-id> ready`, then replace `ready` with `claim`. For both and for acceptance, append e.g. `--verified T1 T2` only for prerequisites whose V-IDs still cover the current inputs. Claim rechecks available slots under a workspace lock. Prefer the ready ticket with the most pending dependents. After verified integration and release, claim again while eligible work remains. Use only its returned attempts, at most two and within the approved cap. If none are available, reconcile existing work before deciding what can run locally.
3. Give each worker its claim, brief, checks and a separate authorized scratch destination named by attempt. Workers return a patch and PASS, ISSUES or BLOCKED with evidence and the attempt ID. They never integrate, run protected operations or delegate again. Do not edit the reserved files or ticket body while work runs. A claimed slot and its resources stay reserved through integration.
4. Inspect the returned patch, exact paths, scope and evidence. For PASS, run the same command with `accept <attempt>` immediately before integrating. Reject unknown, stale, expired or duplicate results. Acceptance checks the reservation only. Recheck the combined changes, including failures caused by interaction between individually passing tickets, before marking tickets verified. Record results and then `release <attempt>`. A failed, cancelled or lost worker never earns a pass. Confirm it has stopped before releasing. If unsure, retain the claim. A one-hour expiry prevents acceptance but cannot free a live writer.

On restart run `status`, then replace it with `recover` for the same offer. This lists expired attempts and changed files or inputs without freeing slots. Inspect each attempt's separate scratch output even when no workspace paths changed. Preserve partial work for review. Only after confirming termination and reconciling output may the coordinator release the exact attempt. If uncertain, keep it held. Recheck authority before dispatch.

## The loop

Repeat while a ticket is ready and the owner has not said stop, pause or cancel (then `workflow/TASK-FOLDER.md` "Stop, pause and cancel"). Use the approved worker/check budget; a paid evaluation needs `workflow/PAID-EVALUATION.md`. Parallel work needs independent tickets and separate files; say how many run.

1. **Pick** a ticket whose dependencies are verified with V-IDs on the current files. A blocked ticket blocks only its dependents.
2. **Checkpoint.** Save the ticket, its files and its check. Before the task's first change, run the focused development baseline once (see impact selection in `../workflow/VERIFICATION.md`). Include every mandatory baseline check, exclude release-only work and record each failing test's name and first error line; later tickets reuse a baseline whose inputs still match: the same environment and base commit, since this task's own changes don't count (TASK-FOLDER "Baseline before this change"). Never rerun the baseline per ticket.
3. **Pick the route.** Keep related tickets in one context. Small route: one ticket, named files only. Build a Fast change locally. It leaves the small route on wider impact or uncertain risk. Reclassify under `../workflow/VISUAL-REVIEW.md` and continue within verified scope. Use workers for independent work that benefits from isolation, with only relevant inputs. Collect `needs human` steps into one request.
4. **Build.** TDD tickets: read `../tdd/SKILL.md` before the first test and follow it at the agreed seam. Docs or config tickets: check the named contract; never report a red/green that didn't happen. Apply AUDIT.md's necessity check; delete what the change replaces. When the ticket's Documents line names a document, update it as `../rule-maker/DOCS.md` says.
5. **Verify.** Run the checks affected by the ticket's files plus every test that failed in the baseline or an earlier ticket; a slow suite (e2e, browser, device) runs here only when the ticket touches what it covers, otherwise leave it out unless required. Reclassify the actual diff before running checks. Give workers the selected checks and deferred release gates. Run independent checks concurrently within resource limits, record durations and reassess overruns using VERIFICATION.md. Record a V-ID: command, result, limits. UI tickets also run `../ui-design/VERIFY.md` under `../rule-maker/rules/DESIGN.md`; design acceptance stays separate. Compare failures by name with `workflow/scripts/compare_failures.py` (`id<TAB>first error line` per line): existing only when the same test fails the same way. Never weaken a test to pass.
6. **Review.** Fast and Standard work gets one integrated review after affected checks pass. Strict work also reviews consequential milestones before dependent work. Include every ticket in the review scope. Before the reviewer starts, snapshot the handed-over files with the same script (`snapshot <project-root> <task-folder> <files>`), put its `S<n>` in the brief and record the FINDINGS line it prints. A review without a snapshot of the bytes it read doesn't count at delivery; `record.py append` warns when a review line has none. `workflow/AUDIT.md` picks the reviewer: `../code-review/SKILL.md` for code, `../writing-for-agents/SKILL.md` plus AUDIT's categories for skills, instructions or docs. Use code-review step 4 for staffing. For Standard work with subagents, one fresh subagent reviews both axes, reading that file. Label self-review. Code-review's step 4b runs when its trigger fires. Never review a diff again that has not changed since its last review.
7. **Repair.** Only a finding as code-review "What counts as a finding" defines it starts a repair; record notes. A code or test repair gets a new snapshot and goes to the same reviewer when available, with only the repair diff, original findings and affected evidence; check and note a records or wording repair. A finding the reviewer calls a user decision, or a fix that changes the approved approach or anything a user would notice, goes to the user before you ship it. New authority needed, two rounds without progress, or a reviewer failing twice blocks the ticket, with the reason.
8. **Close.** Confirm current evidence for every acceptance check after the last repair, rerunning invalidated checks, required device/human checks included. Missing proof stays verification pending; removed work needs a decision, never a passed-test label.
9. **Integrate.** Run a verified ticket group's integration checks before its dependents start.

## Whole-feature review

When every ticket is verified or explicitly closed without a pass, review the whole change against the agreement with the same reviewer selection, plus AUDIT's checks for other callers, failure journeys, cleanup and records. If the trigger fired for any ticket, code-review's step 4b runs again on the whole diff: tickets can combine into a break none shows alone. The integrated review covers each ticket and the whole feature together. Reuse a milestone review that already covered this final state. Never review the same diff twice. When nothing approved is runnable, deliver partial with blockers.

## Changes found mid-way

A material change to behavior, scope, interface, dependency, risk or a protected area pauses only the affected tickets: behavior goes back to `workflow-clarify`, tickets to `workflow-specify`. Missing infrastructure follows `workflow/FALLBACKS.md`; only what it lists may pause work. Check existing installation authority in `../workflow/WORKTREE-DEPENDENCIES.md`.

## Next

Invoke `workflow-deliver` with the ticket list, V-IDs, reviews and blocked tickets. A stop, pause or cancel goes there too, labeled partial, and never comes back here unless the owner asks to continue. Execution is done only when deliver has run. No Git/tracker operations or specialist edits without separate authority.
