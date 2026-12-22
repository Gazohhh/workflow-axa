# Findings

- V1: Prior synthetic scan_reads traces showed a nested design command replaced plan review and a multiline Workflow command left Sharpen active. No live write was tested.
- V2: Current docs_check found 11 notes and no warnings or blockers. The maintenance scan flagged a suite reminder, no conflicts. py is available. The standalone skill copy lacks Claude hooks. Live enforcement is unverified.
- V3: The README splits user commands and omits Codex. The bug flow lacks a route to Reproduce Bug. The Rule Maker mode lists diverge. See the parent audit for evidence.

- V4: Before the repair, the isolated hook let a nested design call end Plan Review with an existing offer. Plain multiline Workflow left Sharpen active. After the repair 9 read-evidence and 16 enforcement tests passed in isolation.
- Review S1: Standards and Spec (independent) failed: Inspect missed live reproduction, the flow index missed Sharpen and an unrelated slash line could hide a subsequent command. Other changes reviewed. The completion baseline was captured late. Verified all 34 original paths and SHA-256 prefixes against S1 independently of its dirty exclusions.
- Review S2: Standards and Spec (independent) passed: the repaired Inspect and bug routes, flow index, slash parser and new regressions. The isolated candidate passed 9 parser and 2 targeted enforcement tests after the added path case.
- V5: The initial full run found a package count diagnostic mismatch. With count and individual differences reported, 19 package tests and 5 routing tests passed.

- Review S3: Standards and Spec (independent) passed: directory count diagnostic and regression fixture. Both reviewers checked the change independently.
- V6: Package validator passed. All 27 manifest entries have a complete directory row and matching invocation policy. The three README, upgrade and mode-table anchor checks passed. docs_check reported 124 reachable documents, 42 notes, no warnings or blockers. Its coverage grew as more links became reachable.
- V7: Full offline run with six jobs took 881.162 seconds. Of 2105 tests, 2084 passed, 20 skipped and one failed (package count diagnostic). V5 records the successful targeted rerun. No other failures. Skips were 16 optional Pillow checks and four platform-specific checks. No full rerun after the fixes. See the task output parent for suite.log.
- V8: Verified the final path set against git diff 5d8ce93 plus untracked files excluding the task records. All 35 paths and SHA-256 prefixes match the most recent S1-S3 snapshots. This separate check covers the late baseline. No live host, installed copy or running thread changed.
