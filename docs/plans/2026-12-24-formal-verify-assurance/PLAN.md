# Make formal-verify's checks as strong as they claim

## Current checkpoint
- Updated / phase: 2026-12-24; released as 2.24.0, waiting for owner acceptance
- Playbook: docs-tests; modifiers none — agent instructions change; scope: the task; classification question: not asked
- Agreement (gate one): agreed in the owner's brief of 2026-12-24 (goal, decisions, limits and experiments 1 to 6)
- Offer: #3
- Implementation: T1 done; T2 commits, tag and push, then the installs
- Verification / owner acceptance: V1 to V3 passed; acceptance pending
- Blockers: none
- Changed files: skills/formal-verify/SKILL.md, CREATE.md, MAINTAIN.md
- Next safe action: check the installed copies, then remove the output folder when the owner accepts and nobody needs its files

## Working context
- Owner: Cem; repository workflow-axa, branch main at 6d141dc, main checkout
- Rules: READY (AGENTS.md, CLAUDE.md, CORE, START, OPERATIONS read). Hook files pass the local check; live registration unverified
- Test output: `.artifacts/2026-12-24-formal-verify-assurance/`; remove after the owner accepts the result
- Authority from the owner, 2026-12-24: at most 12 agent runs (GPT 6.3 Astra and Opus 5.6); download tla2tools.jar v1.7.4 into the output folder; file operations in one new test folder on one Android emulator
- The app whose check served as the test subject is read-only and stays unnamed in these records (owner, 2026-12-24)

## Goal and acceptance
Checks are as strong as their label says, and nobody reads a bounded check as a mathematical proof. Owner's extra words: "Do not overcomplicate the skill."

Approach source: `docs/spar/2026-12-24-formal-verify/SPAR.md`, revision 4.
