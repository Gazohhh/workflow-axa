# Fewer interruptions and less repeated work

## Current checkpoint
- Updated / phase: 2026-12-12, release verification
- Recipe: feature with Security and Compatibility. Change how permissions survive routine work and how reviews scale. Scope: this task. Classification question: not asked.
- Rules: READY. AGENTS.md, installed START, CORE, READINESS, POLICY, SECURITY and COMPATIBILITY. Stamp NONE, docs check 0 blocking, 11 advisory notes.
- Agreement (gate one): agreed, agreement 1, 2026-12-12, D1
- Offer: #3 approved for release (D6). Implementation #1 approved from summary (D3, conversation evidence)
- Implementation: implemented, integrated review S3
- Verification / owner acceptance: Offline checks passed (V8-V10), 15 skips. Live acceptance pending.
- Blockers: none
- Changed files: 30 files listed under S3 in completion.json plus task records.
- Scope paths: `hooks/`, `skills/`, `tests/`, `tools/`, `docs/`, `README.md`, `CONTEXT.md`
- Next safe action: Verify the release commit, publish both refs, then install and compare all three copies.

## Working context
Owner, D:/workflow-axa, main at 164ae53, initially clean. This ten-session review covers new problems after the earlier speed release. Keep its records separate. Python 3.14.2, package 2.16.0, rules 1.9.1. Installed Codex rules 1.9.0.
Use ignored .artifacts/2026-12-12-workflow-efficiency/ for a private isolated candidate and necessary evidence. Keep candidate for inspection. Preserve protected output and remove only disposable output owned by this task.

## Agreement
Owner accepted the retrospective recommendations on 2026-12-12. Preserve existing protections and historical decisions. Keep one approval for ordinary changes, separate material decisions and ask only when the owner needs to choose. Restore locked dependencies only under applicable explicit policy. No release, live installation, global configuration, paid evaluation or external writes.

| Requirement from retrospective | Journey and evidence | Acceptance | Work |
|---|---|---|---|
| R1 Remember authorized installs | J1, E1 | A1 Bind exact approved installs to task, root, target and verified offer in hooks and workflow. An unrelated answer or verified resume preserves the grant. Reject withdrawal, changed commands, compound commands, other roots and missing evidence. Keep strict project policy. | T1 |
| R2 Cover supporting files | J2, E2 | A2 Bound supporting paths up front. Show differences from a verified approved base with full details accessible. Preserve historical formats and child limits. Test out-of-scope paths, changed operations, tampering and missing bases through offer and replay tests. | T2 |
| R3 Scale reviews and batch progress | J3, E3 | A3 Align workflow phases, grilling, review and resume around Fast, Standard and Strict. Resolve technical details independently, group owner choices, use existing batch edits, recover at milestones and recheck changed evidence. Check routine, interrupted and sensitive journeys including failed checks. | T3 |
| R4 Measure overhead | J4, E4 | A4 Extend offline evaluation around tools/grade_trace.py. Use synthetic traces for repeat prompts, record calls, review activity, tokens and timing. Distinguish legitimate pauses, missing measurements and unsafe authorizations. | T4 |
| R5 Check guidance against behavior | J5, E5 | A5 Check README, CONTEXT, architecture, rule contracts and test guidance against implementation. Account for version drift and old approvals without replacing installed copies. Review integrated diff and report limits. | T5 |

## Outcome

The reviewed candidate is in the source checkout. S3 lists the files. Agreement 1, offer #1 and D3 cover the work.

- R1/A1 verified offline (T1, V2, V9, V10). The hook checks scoped grants, command, dependency inputs, task and withdrawal. Unsupported commands, monorepo workspaces and legacy gates need direct permission.
- R2/A2 verified offline (T2, V3, V10). Covered supporting files proceed. A compact revision requires prior approval evidence. A lost approval needs a full decision.
- R3/A3 verified as instructions and contract tests (T3, V4, V10). Risk determines review effort, related updates are batched and the agent reuses valid context. Live agent behavior remains unverified.
- R4/A4 verified on synthetic traces (T4, V5, V10). The grader records available timing, token and call metrics. No measured live improvement claimed.
- R5/A5 verified (T5, V7, V8, V10). Reviewed documentation, updated the candidate rules fingerprint and left installed versions unchanged.

Kept the isolated candidate and final suite log for verification under the recorded output parent. No host configuration, release, paid evaluation, package installation or publishing. Live use requires a separate rollout.

## Release revision

- R6 / A6: On 2026-12-12 the owner requested a new Git release of the completed work and installation of that version in both Claude profiles and Codex. The earlier exclusions remain historical. Use 2.17.0, rules 1.9.2, origin/main and v2.17.0. Preserve unrelated work and local customizations. No live paid runs. Check remote identity, package contents, installed versions and recovery options. Do not restart running sessions.
