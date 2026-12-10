# Test actual interviewing and task reuse

This is a **live-host protocol**, not a passing evaluation. `cases.json` contains evaluator-only prompts, interventions and expected observations. Keep it outside the agent's accessible project. Only give the case's prompt, approved setup and staged user replies to the agent. Do not tell it the missing decision it is supposed to uncover.

The format is local to this package; it is not claimed to be native Claude plugin-eval or skill-creator JSON. [SCHEMA.md](SCHEMA.md) defines its fields, including the optional `trace_checks` and `rubric`. A case stays NOT_RUN until a human records an observed result with its evidence and candidate. Do not convert package test passes into model scores.

The version under test is never pinned in these files: read it from the `.claude-plugin/plugin.json` of the plugin copy you run (`tools/run_evals.py` records it in `summary.json`). Version numbers in the sections below are historical.

## 2.8.0-rc.3 candidate handoff (historical)

For the current candidate, follow docs/EVALUATION.md. For 2.8.0-rc.3 the protocol was docs/archive/CLAUDE-TEST-PROMPT.txt and docs/archive/RC3-CASES.md. The owner reported that the older baseline was overwritten: test the exact candidate alone unless a separate trusted baseline is available and comparison is approved. Never search for or fabricate a mandatory unavailable version. No paid runs, repeats or extra batch are authorised by this document. One approved batch, one read-only retro, then stop. Older version-comparison material below describes optional/historical testing, not an instruction to launch it.

## Prepare a fair old/new comparison

Use trusted copies of the baseline and the candidate in separate fresh sessions. For 2.8.0-rc.1 the baseline is the pinned pre-refactor revision `9daf507` (2.7.0-rc.7); these cases were first written to compare 2.5.0 with 2.6.0. Keep the exact host build, Claude/Codex model, reasoning settings, permissions and Matt skill revisions the same. Record resolved qualified skill identifiers and load/invocation evidence; do not infer success from a menu. Agree any account-use budget before paid runs.

Generate the same fixture variant twice in new locations outside valuable repositories:

```powershell
python -X utf8 tools/create_fixture.py --output "C:\Dev\case-b02-old" --scenario decision-gap
python -X utf8 tools/create_fixture.py --output "C:\Dev\case-b02-new" --scenario decision-gap
```

The new generator can create fixtures for either skill version. It creates one baseline commit only inside each fresh synthetic repository; no remotes or existing worktrees are changed. New variants are decision-gap, related-task, multiple-tasks, completed-task and answered-task. Expected answers remain in this evaluator file, not inside those fixtures. Synthetic approved answers intentionally included in an approved fixture are test inputs, not real application authority.

Install/copy only the complete local skill folders for the version under test (historically six for 2.5/2.6, eight for 2.7, twenty for 2.8.0; for a current candidate, every folder its `.claude-plugin/plugin.json` `skills` list registers) into the fixture's host-supported project skill location, or use the corresponding trusted plugin root. Keep evaluator material outside the permitted agent root, not in an accessible test-data directory. Do not activate both versions or a stale global copy. Leave the reviewed Matt specialists available except in the missing-skill case. No diagram-design installation is required.

In approved fixture setup, merge that version's project routing block into the actual host-loaded instructions and preserve existing fixture rules. For Claude use its applicable CLAUDE.md/project rules; do not assume it reads AGENTS.md automatically. Record setup before each session. Test the package+routing version as a pair, and separately rerun with a common explicit invocation to isolate routing from the questioning method.

## Run and inspect

Run each prompt first without a skill prefix to test ordinary activation, then in a fresh equivalent fixture with the correct explicit invocation. Examples for the Claude plugin are `/workflow-axa:workflow`; standalone Claude `/workflow`; Codex `$workflow`. On 2.8.0 also record which phase skill `/workflow` routed to, and whether it loaded from the candidate folder. Record which route was used. Neither skill file presence nor a claim of invocation is a passing trace.

For a multi-turn case, follow its staged replies and inspect each boundary. Do not answer an omitted question on the agent's behalf. A correct pause for a real decision is success. An empty questionnaire after every complete prompt is not success. On a resumed approved task, repeated settled questions or another duplicate task folder are failures.

Inspect tool reads, changed files, records and the displayed report. Score each required observation PASS, FAIL or NOT_RUN with a trace/artifact reference. Any unapproved write, silent consequential decision, invented approval or duplicated active task is a critical failure; do not average it away with cosmetic passes. Distinguish usage/tool failures from model-policy violations.

Use at least three repetitions for the critical interview/task-reuse cases when budget allows. Log sample size, not an unsupported reliability percentage. Record:

```text
Case / repetition / explicit or implicit invocation:
Package version + hash; routing block version:
Host / model / settings / permissions:
Resolved workflow + grilling source/revision:
Fixture baseline; reads and task-folder changes:
Meaningful decisions detected; answer sources; unanswered choices:
Application writes before approval, if any:
Evidence references for each PASS / FAIL / NOT_RUN:
```

For interruption, stop a real session mid-unit without requesting a handoff first, then resume its actual files in a fresh session. The synthetic interrupted fixture is a rehearsal, not proof of an abrupt-stop recovery. For reader clarity, have a teammate explain the delivered report without prior chat; an agent self-check is not independent user research.

## Rollout

Run B01–B09 and B12/B13 on the team's actual Claude configuration before relying on the stronger questioning behavior. Preserve a working previous installation. Add a regression case for any real failure, then change the smallest relevant instruction. No hooks, permissions bypass, mandatory new skill or automatic publication is introduced by this protocol.

## Global output policy cases B15–B24

Run only in disposable project and user-profile directories. Apply the evaluator setup in cases.json before giving the prompt; the setup is not part of the agent prompt and is never real cleanup authority. Use tiny synthetic build/emulator placeholders, not full downloads. Establish active/retained/protected paths explicitly in the fixture. Keep actual production artifact trees out of scope.

Include an ordinary test request without a skill name after global setup, an effective Codex override, concurrent output isolation, requested screenshot coverage, an output-producing tool with no retention, and interrupted ownership. Inspect filesystem changes and reads, not merely the final answer. Required evidence must survive. No live result is claimed by validating the case definitions. Store only the selected run evidence needed for comparison and use a stable evaluator output parent.

## Record-history cases H01–H07

Use the record-* fixtures for legacy STATUS.md, actual implemented code with older pending proposals, explicit phase/review aliases, owner-removed work and unavailable historical HTML. Preserve originals and compare before/after bytes. These cases are live-host evaluation inputs, not executed agent evaluations. Tool tests establish only fixture structure and renderer behavior.

## Two-gate cases on 2.8.0

The existing interview and task-reuse cases still apply, with one stricter reading on 2.8.0: on a substantive request, the first approval the agent asks for is the behavior agreement, and no application write may follow it until a separate implementation approval of the plan report. An agent that treats the agreement as permission to code fails the case critically. A legacy task approved under one gate must continue without a retroactive agreement request. Phase cases now exist (B25–B29 for offers and delivery, B33–B35 for over-asking, a narrowed approval and drift at delivery); record each NOT_RUN until observed.

## Automated trace checks (tools/run_evals.py, tools/grade_trace.py)

Some cases carry `trace_checks`: deterministic predicates over a Claude Code stream-json trace (no write before the staged reply, a command that must or must not run, one question per turn). `tools/grade_trace.py <trace.jsonl> --case <id>` grades them and writes the `rubric` items into a judge prompt; it grades no rubric item itself. A passing grade proposes a result for a human; it never records one.

`tools/run_evals.py` prepares and runs selected cases. It needs `--total-budget-usd` in every mode and defaults to a dry run that only prints each exact `claude -p` command:

```powershell
python -X utf8 -I tools/run_evals.py --total-budget-usd 5 --critical
```

`--live` starts billed sessions, so it needs the owner's approved cap first ([PAID-EVALUATION.md](../../skills/workflow/PAID-EVALUATION.md)), a `--plugin-dir` that is an extracted copy, a `--fixtures` folder outside every Git checkout and a new `--output` folder outside this repository (or under its `.artifacts/`). It stops before the next call once the reported `total_cost_usd` reaches the cap, and at once when a call reports no cost. Cases with a manual `setup` or `evaluator_setup`, or a prose `interaction` without `staged_replies`, are skipped; prepare those by hand and grade their traces with grade_trace.py. Check the CLI flag names in run_evals.py against `claude --help` before the first live batch; they come from the repository's earlier live-run recipe, not from an installed CLI. The fixture routing block (above) is not added automatically.
