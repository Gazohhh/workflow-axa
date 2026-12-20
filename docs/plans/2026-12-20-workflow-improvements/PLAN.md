# Workflow AXA improvements · Plan v1

## Current checkpoint

- **20 December 2026 · Candidate under verification.** The owner approved this plan and explicitly requested implementation on condition that Grilling remain in place and unchanged. Verified before editing and after integration. See [decisions](DECISIONS.md) and [evidence](FINDINGS.md).
- **Goal.** Reduce interruptions and repeated work while keeping requirements, decision history, independent review and approval boundaries reliable.
- **Baseline.** Repository d52806f, package 2.20.1, rules 1.11.0. Release candidate 2.21.0 retains rules 1.11.0. Installed copies and live hook registrations require separate verification.
- **Owner.** The coordinator maintains the plan, assigns work and integrates verified changes. Only the owner can approve implementation or change its scope.
- **Next safe action.** Prepare and verify the local distribution only. Independent repair review passed (V5–V7). The bounded Claude Code hook check passed (V8–V9). Relaunch stale parent applications before relying on the updated user PATH. Five-task measurement and release verification remain open. No installation or publication approved.
- **Open risk.** The experimental draft logic let workers proceed after a reversal or later restriction. Exclude that implementation.

## What the team should experience

Start with `/workflow`. Resolve genuine product questions together. Show one current plan with the intended result, exclusions, checks and parallel work. Keep requirements confirmation distinct from permission to implement. Ask for implementation approval once per unchanged scope. Give a clear reason whenever another decision is necessary.

For example, a device reconnect fix includes its provider, adjacent regression test and focused checks on the first offer. A newly discovered file already covered by that offer goes in the next checkpoint. An uncovered file needs a grouped extension. Changing reconnect behavior, installing a dependency or pushing code requires its own applicable authorization.

## Delivery order

| Ticket | Work and owner files | Depends on | Acceptance |
|---|---|---|---|
| T1 | Make approval scope predictable in workflow-specify and workflow/VISUAL-REVIEW.md. Trace tests, fixtures, types, docs and callers before presenting the offer. Use exact paths or narrow directories. | None | Both replay examples need one initial decision and no follow-up for listed tests. Unlisted paths, changed purposes and protected operations still stop. |
| T2 | Make handoffs reliable in workflow/TASK-FOLDER.md and TASK-HISTORY.md. Put the navigation guidance in the existing checkpoint. | None | A fresh reader identifies the goal, current decision, authority, last verified result, unresolved evidence and exact next action from the records alone. |
| T3 | Check hook health and revision behavior in an isolated candidate. Align workflow-specify, offers.py and hook contracts with actual enforcement. | T1 | Missing runtime or registration produces a visible, accurate status. Reversal, narrowing, revocation and chained revisions prevent stale work. No fabricated approval or cross-workspace reuse. |
| T4 | Shorten routine work in workflow, workflow-execute, workflow-deliver and VERIFICATION.md. Apply the existing lightweight route consistently. | T1, T2 | An eligible lightweight edit uses one Work line in PLAN. A small behavior fix retains its ticket. Reuse unchanged evidence only where permitted. Mandatory checks still run. |
| T5 | Schedule independent tickets and recover interrupted work in workflow-execute and swarm.py. | T2, T3 | No overlapping writers, duplicate claims or accepted late results. Preserve partial output. Demonstrate refill after verified completion and safe recovery after worker and coordinator exits. |
| T6 | Reconcile the candidate, tests and team guidance in tests/, tools/, CONTEXT.md, README.md, docs/ARCHITECTURE.md and docs/RULE-CONTRACTS.md where affected. | T3, T4, T5 | Independent integrated review, targeted regressions and applicable wider checks pass. Document platform gaps and compare results against the measures below. |

T1 and T2 can run together. T3 and T4 can overlap with separate file ownership. T5 follows the authority checks. One coordinator integrates and reviews shared records throughout.

## Rules for implementation

### Current documents and revisions

- PLAN holds current requirements, scope, status, blockers and next action. TODO holds active tickets, dependencies and verification state. FINDINGS holds evidence. DECISIONS preserves old and new wording, reason, date and the actual decision reference. Keep historical links and completed evidence usable.
- Display one plan version for readers. Preserve existing agreement, revision, ticket and approval identifiers internally. A version number never proves approval.
- Show pending changes separately. Merge accepted changes into the current text and retire conflicting wording. Preserve the last confirmed scope and any immediate restrictions. If authority is uncertain, pause affected work. Continue unrelated work only under a separately valid approval.
- Point agents to the current checkpoint through the existing project index. Preserve the current report renderer. No additional permanent handoff document.

### Faster execution without weaker checks

- Keep one team entry point and the four internal phases. Reuse an unchanged brief in the same context. Read again after a handoff, revision, changed inputs or missing context.
- Reuse verification only when the check permits it and command, inputs, environment and evidence still match. Run affected checks after edits and integrated checks for interactions. Never skip mandatory project suites. Changing another project's test policy is outside this plan.
- Keep independent review. Recheck repairs and their affected callers. Reopen broader review when behavior, shared contracts or risk changes.
- On the existing approval summary, show **Auto**, **one at a time** or an explicit maximum for parallel work. Small jobs use one worker without another prompt. Auto starts with at most two authorized builders. A higher limit requires explicit delegation coverage, independent ready tickets, host capacity and evidence of benefit. Never fill slots for their own sake.
- Assign one writer per file and shared resource. Isolate uncertain overlap or serialize it. Review and integrate before marking a ticket verified. Refill from eligible work that unblocks the most dependent tickets.
- Expiry alone cannot prove a writer stopped. Confirm termination or isolate the old attempt before reassignment. Preserve changed files for review and reject late results.

## Evidence and limits

| Observation | Decision |
|---|---|
| In the handoff comparison only the indexed reader named the unresolved removal check and precise next step. | Improve checkpoint navigation. One comparison cannot establish a universal effect. |
| Both small-fix submissions passed 12 hidden checks. Both holdout submissions passed six. Including adjacent tests removed one scripted question in each case. | Name supporting files upfront. Real owner waiting time was not measured. |
| Four review variants each identified all three planted defects. Each of four separate analytics checks uniquely detected a planted defect. | Remove duplicate instructions cautiously. Keep distinct checks and independent review. |
| Two shared, two isolated and four isolated workers passed 42 checks each. Dispatch to final edit took about 35, 26 and 39 seconds respectively. | Start small. One run per setup with staggered launches does not establish an optimum. Eight and sixteen were scheduler tests only. |
| Forced simultaneous writes to the same file lost an edit in 20 of 20 shared trials. Separate copies exposed conflicts. Disjoint edits survived. | Require ownership and explicit integration. |
| A process exit with simulated lease expiry preserved partial work and reclaimed an untouched ticket. The draft prototype failed two additional authority cases. | Test recovery separately from permission changes. Keep the existing stricter behavior until a safe replacement passes. |
| Codex and Claude agreed on six scope decisions from the same text. | Preserve shared standards. Actual hook enforcement across hosts remains unverified. |

The two live batches used 4 and 16 sessions respectively. No further paid work is authorized here. The holdout covered one change within a historical task. These exercises did not measure end-to-end speed across a team.

## Verification and release decision

1. Reproduce each failure before editing. Start with approval, transition, scope model, scheduler, baseline and verification-plan tests from tests/README.md. Add regressions for reversals, chained restrictions, stale attempts, overlapping resources and missing runtimes. Preserve existing failures as evidence.
2. Verify old task compatibility, checkpoint accuracy, current report rendering and protected operations. Run the validator, related checks and applicable wider suite in isolation. Record failures, skips and untested host behavior separately. Block release on lost history, weaker authorization, missed defects or lost work.
3. During the next five comparable ordinary tasks, record time to first build and verified completion, owner wait, approval questions by reason, rework, conflicts, missed defects and usage. Separate idle time and compare similar tasks. Target at least 50% fewer avoidable questions and 20% lower median completion time with no quality regression. Treat unmatched or sparse results as inconclusive.
4. If a change fails, revert that candidate independently and preserve the stricter working behavior. Keep the prior installed version untouched. Report results before proposing distribution.

## Deferred and excluded

Keep Reframe and Retro independently available. Consider Sharpen as a manual companion after a separate source, licence and overlap check. No automatic extra phase, blanket rewrite of specialist skills, historical renumbering or mandatory agent count. D4 covers only the user PATH correction and two completed checks. No installation, further configuration, live hook replacement, other-project changes, commits, pushes, deployment or further paid evaluations.

Related records: [December 12 efficiency work](../2026-12-12-workflow-efficiency/PLAN.md) and [December 16 evolution work](../2026-12-16-workflow-evolution/PLAN.md). Their decisions apply only to their recorded scopes.
