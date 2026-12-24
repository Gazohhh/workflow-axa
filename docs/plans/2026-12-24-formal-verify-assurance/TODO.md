# Work in order

- [x] T1 R1 R2 R3 R4 Put the reviewed text into the three formal-verify files; verified: V1, V2, V3
  - Scope: skills/formal-verify/SKILL.md, CREATE.md, MAINTAIN.md; nothing else in the skill folder
  - TDD: no, instruction text; the existing tests read the required phrases
  - How to verify: the three files equal the reviewed text; `python -X utf8 -I tools/quick_check.py` passes
  - Documents: none
  - Rules: AGENTS.md, writing-for-agents

- [ ] T2 Release 2.24.0
  - Scope: version labels, CHANGELOG, UPGRADE, VALIDATION, records; commit, tag, push; refresh the installed copies
  - How to verify: full suite and validator; ZIP equals the release commit; installed copies equal the ZIP
