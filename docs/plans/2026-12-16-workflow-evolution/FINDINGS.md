# Evidence and review

## Repository observations

- E1. Checkout 9f16be2, package 2.19.0, rules 1.11.0. The installed rules manifest matched during research. No live registration inferred. The earlier redesign and Blast Radius tasks were delivered. The December efficiency work addressed a narrower goal. This cross-cutting proposal has its own records and inherits no permissions.
- E2. [December findings](../2026-12-12-workflow-efficiency/FINDINGS.md) document repeated summaries. [Offer code](../../../skills/workflow/scripts/offers.py) selects compact format only for eligible approved predecessors. A replacement can still print the entire behavior field. The prior research sample of 60 historical offers contained no format 6 examples. It cannot diagnose a particular live session.
- E3. [Grilling](../../../skills/grilling/SKILL.md) already requires substantive discovery. [Clarify](../../../skills/workflow-clarify/SKILL.md) distinguishes answers from agreement. Strengthen observable results and test the distinction.
- E4. [Impact analysis](../../../skills/blast-radius/BLAST-RADIUS.md) already has direct, planning and review forms. The [flow index](../../../skills/workflow/flows/INDEX.md) and its callers need a single registered destination.
- E5. [Archived Retro](../../archive/skills/retro/SKILL.md) was user-initiated. [Digest helper](../../../tools/digest_sessions.py) targets Claude transcripts and ordinarily exports abbreviated messages. Its counts are heuristic. No private sessions were inspected.
- E6. [Existing formal models](../../formal/README.md) include Python state checks and a TLA+ specification. Extend the tested models first. No claim that TLC has run.
- E7. [Writing rules](../../../skills/workflow/WRITING.md) already own common human prose and Unslop. [Credits](../../../VENDORED-SKILLS.md) establish which local skills are maintained adaptations. Upstream changes are candidates, not mandatory replacements.

## Opus 5.5 round one

Accepted the recommendation to count every round before changing the interface, preserve the Grilling stop conditions, promote one impact method, isolate the terminology migration, and compute ticket readiness without a background service. An explicit two-worker pilot gives us a basis for evaluating automatic scheduling.

Adjusted three suggestions. Add Reframe as a directly callable skill because a terminology study can be the entire requested output. Package a restricted Retro reader only after privacy tests because the existing helper exports text. Use independently verifiable batches without forcing a release per batch because release authority is separate.

## Opus 5.5 round two

Opus conditionally endorsed the revised plan. The owner supplied an external [Pstack Reframe skill](https://raw.githubusercontent.com/cursor/plugins/ddb8f8d2a0ba1b73f23431b5f03c80a3dfc6a108/pstack/skills/reframe/SKILL.md). Its [MIT license](https://raw.githubusercontent.com/cursor/plugins/ddb8f8d2a0ba1b73f23431b5f03c80a3dfc6a108/pstack/LICENSE) credits Lauren Tan. Both were checked at the same commit. AXA has no local Reframe to restore. T8 therefore adds a new adaptation.

The original questions had already been presented. DECISIONS preserves them and distinguishes mandatory Grilling from optional extra confirmation, and the explicit pilot from later automation. The remaining review points are acceptance criteria in TODO. No third review or owner approval is implied.

## Subsequent owner answers

The owner answered original Q1 A and Q2 A. D1 and D2 supersede the separate opt-in pilot recommendation. T10 now tests automatic dispatch within approved scope from the start. T11 retains the performance comparison. The reviewers did not assess this later change.

## Formal verification source check

The [creation skill](https://raw.githubusercontent.com/cursor/plugins/517abfc0311ccf5c1270b638da08229cf3bf140b/pstack/skills/create-formal-verification-skill/SKILL.md) generates a project-specific verification skill and requires a deliberate failure. The [maintenance skill](https://raw.githubusercontent.com/cursor/plugins/517abfc0311ccf5c1270b638da08229cf3bf140b/pstack/skills/maintain-formal-verification-skill/SKILL.md) checks whether the model still matches the code. Each upstream folder contains just SKILL.md. The [Pstack license](https://raw.githubusercontent.com/cursor/plugins/517abfc0311ccf5c1270b638da08229cf3bf140b/pstack/LICENSE) is MIT, copyright 2026 Lauren Tan. All 63 canonical Pstack SKILL.md blob IDs at 517abfc0311ccf5c1270b638da08229cf3bf140b matched ddb8f8d2a0ba1b73f23431b5f03c80a3dfc6a108, including Reframe. Retain the earlier Reframe pin and the newer formal verification pin. This comparison excludes helpers and harness mirrors.

AXA already documents WriteSafe, Immediate and terminal-state properties in [formal models](../../formal/README.md). [Model tests](../../../tests/test_offer_model.py) include bounded exploration, negative controls and comparisons with hook behavior. The bounds differ between checks. Record each separately. Reading these files does not establish a passing run.

## Opus 5.5 round three

Conditional support for one specialist with three modes, following the Verify App precedent. Check mode cannot modify models. Creation and maintenance require approved write scope. The reviewer lacked upstream access. The coordinator checked both source files and the license directly. Pstack selects tools by property and suggests TLA+ for ordering. AXA will report plain event traces without requiring Pstack Statechart. Use existing Python bounded checks first and report missing tools honestly. Reuse the [formal evidence rules](../../../skills/workflow/VERIFICATION.md) and verify changed implementation behavior separately.

## Opus 5.5 round four

Conditional endorsement of the revised architecture. Incorporated all five requests: explicit cap and legacy regression, serial checks until T9, exact source pins, current checkpoint and review history, and the original versus adapted count in T12. These are planning changes only. Neither reviewer verified an implementation.

## Pre-implementation baseline at 9f16be2
- E8. Calling offers.differences with compact=True on a ten-sentence example changing only sentence eight returned all nine unchanged sentences. Source manifest and skill directory sets match at 22. Nine flows excluding INDEX and TEMPLATE.
- E9. Separate nine-file copies of tests/fixtures/project under %TEMP%/axa-evolution-scoreboard-997q2clw (gpt and opus-5-5) had identical path/content digest 2b16c9c8b0b6a12cffbe6227f78f0797dcb5ea769ab37bf1377fc1c44b7abce3. Python unittest discovery passed 3/3 in each. No commits. These are offline baseline tests only. Live GPT and Opus 5.5 NOT_RUN. Local subscription logins do not establish free evaluation. Zero evaluation calls or retries.
- E10. Fresh scope review identified registration and license paths, isolation, distinct task outputs and manual activation. Included in the offer and execution notes.

- Review S1: integrated (independent) passed: 14-ticket scope and tests. The one manual activation issue was corrected and independently rechecked in S2.
- Review S2: integrated (independent) passed: manual-only creation wording and host metadata regression, writing duplicate resolved.
- V1: Base validator passed with 22 registrations. New impact routing tests initially failed. The candidate validator now passes with 26. The skill and upstream inventory is in INVENTORY.md.
- V2: Approval helper and hook revision tests passed. A change to R8 repeats zero unrelated sentences. See BASELINE.md for the synthetic comparison.
- V3: Scheduler initially lacked a command, then passed 15 isolated cases including two mixed-cap and duplicate-key fixes. Coordinator checks remain mandatory. No live dispatch measured.
- V4: Retro reader failed before implementation, then passed distinct synthetic Claude and Codex inputs and rejected malformed, out-of-bounds and duplicate sessions.
- V5: Isolated hooks under .artifacts/2026-12-16-workflow-evolution/candidate/hooks accept both Playbook and Recipe and guard direct read-only specialists. 14 isolated enforcement tests passed. Root hook files untouched. An isolated full-suite attempt could not archive the historical rollback commit from the nested directory. The checkout rollback test passed separately.
- V6: No paid evaluation, activation or manual formal study. See E9 and BASELINE.md. Installed behavior, execution of generated project skills, live model choices and performance gains remain unverified.

- Review S3: coordinator (self) passed: upgrade and validation notes, test README and behavioral expectations match the new locations and observed results. Existing flow keys remain readable.
- V7: Checkout py -X utf8 -I tools/run_shards.py ran 2082 tests in 161.463s, OK (skipped=20). No failures. A prior writing-rule duplication failure was corrected. py -X utf8 -I tools/validate.py passed for 26 skills on both trees. Final test_flows.py ran 25 OK and isolated test_release.py ran 10 OK. git diff --check passed.
- V8: docs_check.py on changed paths reported zero blockers, nine warnings for historical paths or examples, and eleven advisory notes. Corrected stale Blast Radius pointers in tests/README.md and flow fixtures. Test-change warnings reviewed against prior assertions. They update ownership, counts, metadata and wording. Full run log recheck.log, isolated evidence candidate-hook2.log, docs-final.log under .artifacts/2026-12-16-workflow-evolution.
- V9: Synthetic paired scoreboard unit processes measured separately in BASELINE.md. This is not a live scheduling benchmark. Identity, selection and behavior inside fresh GPT or Opus sessions remain unknown.
