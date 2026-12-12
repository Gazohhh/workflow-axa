# Work

All tickets follow root AGENTS.md in the isolated candidate. Update corresponding instructions and remove conflicting guidance. Use test-first development for code and scenario checks for prose. Offline checks cannot prove live behavior. Output and exclusions follow PLAN.

| Ticket | What needs to happen | Status | Dependencies |
|---|---|---|---|
| R1/T1 | Remember authorized installs | Verified | none |
| R2/T2 | Cover supporting files | Verified | T1 |
| R3/T3 | Scale reviews and batch progress | Verified | T2 |
| R4/T4 | Measure overhead | Verified | T3 |
| R5/T5 | Check guidance against behavior | Verified | T4 |

## Tickets

### R1/T1 - Remember authorized installs
Status: Verified

Bind exact approved installs to task, root, target and verified offer in hooks and workflow. An unrelated answer or verified resume preserves the grant. Reject withdrawal, changed commands, compound commands, other roots and missing evidence. Keep strict project policy.

How to verify: python -X utf8 -m unittest discover -s tests -p "test_approval*.py" from candidate root. Expect no new failures.

Verification: V2, V9, V10 (offline)

References: R1, A1, E1

### R2/T2 - Cover supporting files
Status: Verified

Bound supporting paths up front. Show differences from a verified approved base with full details accessible. Preserve historical formats and child limits. Test out-of-scope paths, changed operations, tampering and missing bases through offer and replay tests.

How to verify: python -X utf8 -m unittest discover -s tests -p "test_offer*.py" from candidate root. Expect no new failures.

Verification: V3, V10 (offline)

References: R2, A2, E2

### R3/T3 - Scale reviews and batch progress
Status: Verified

Align workflow phases, grilling, review and resume around Fast, Standard and Strict. Resolve technical details independently, group owner choices, use existing batch edits, recover at milestones and recheck changed evidence. Check routine, interrupted and sensitive journeys including failed checks.

How to verify: python -X utf8 -m unittest discover -s tests -p "test_behavioral*.py" from candidate root. Expect no new failures.

Verification: V4, V10 (offline)

References: R3, A3, E3

### R4/T4 - Measure overhead
Status: Verified

Extend offline evaluation around tools/grade_trace.py. Use synthetic traces for repeat prompts, record calls, review activity, tokens and timing. Distinguish legitimate pauses, missing measurements and unsafe authorizations.

How to verify: python -X utf8 -m unittest discover -s tests -p "test_eval*.py" from candidate root. Expect no new failures.

Verification: V5, V10 (offline)

References: R4, A4, E4

### R5/T5 - Check guidance against behavior
Status: Verified

Check README, CONTEXT, architecture, rule contracts and test guidance against implementation. Account for version drift and old approvals without replacing installed copies. Review integrated diff and report limits.

How to verify: python -X utf8 -I tools/validate.py and python -X utf8 -I tools/run_shards.py from candidate root. Expect no new failures.

Verification: V7, V8, V10 (offline)

References: R5, A5, E5

## Review requirements

- T1 covers approval.py and phase_gate.py. For locked restores check unchanged manifest and lockfile, workspace, command and applicable policy. A change to either input invalidates reuse. Exercise both entry points.
- T2 verifies an approved base, including its provenance. Show removals and delegation changes too. Fall back to the full presentation on any missing or unverified base.
- T3 and T4 check one ordinary implementation approval, no repeat for covered work and fresh decisions after revocation or changed risk. Measure administrative calls, generated tokens and active time separately against comparable runs. Targets are reductions of 70%, 40-60% and 30-50% respectively, not offline guarantees.
- Additional checks from the candidate root: python -X utf8 -m unittest discover -s tests -p "test_phase_gate*.py" and python -X utf8 -m unittest discover -s tests -p "test_transcript_replay.py".

### R6/T6 - Publish and install workflow-axa 2.17.0
Status: Not started

Update plugin and rule versions, fingerprints, README, upgrade and release notes. Check the original reviewed files, commit only the reviewed work and release records, run python -X utf8 -I tools/verification_summary.py --run --write VALIDATION.md on a clean commit, check ancestry and build the release ZIP under the task output parent. TDD: no new behavior. Validate archive and version contracts. Push main and the new tag without rewriting history. Verify both refs before updating the two user plugins and 22 Codex skills. Preserve local modifications and previous copies. Check installed payloads, distinguish on-disk state from running sessions. Stop affected deployment on mismatch.

References: AGENTS.md, README.md, UPGRADE.md, R6, A6, E6. Depends on T1-T5.
