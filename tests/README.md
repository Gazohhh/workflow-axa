# Local evaluation

## Current fast path

Run from the repository root:

```powershell
python -X utf8 -I tools/quick_check.py            # validator + the test modules related to your changed files
python -X utf8 -I tools/quick_check.py --list     # show what it would run, and why; runs nothing
python -X utf8 -I tools/run_shards.py             # the full suite in parallel processes (about 4 minutes)
python -X utf8 -I tools/run_shards.py --record    # the same, and refresh tests/timings.json
```

- `quick_check.py` reads the changed files from `git diff HEAD` plus untracked files (`--staged` reads the index). It leaves out tests that `tests/timings.json` records at 60 seconds or more and lists them as NOT RUN; `--all-tests` runs them. A module that never names the changed file is not selected, so it is not the full suite.
- `run_shards.py` splits slow modules into classes or single tests from `tests/timings.json`. The serial `unittest discover` run takes over an hour.
- CI (`.github/workflows/ci.yml`) runs the validator and the full suite in four shards on Windows and Ubuntu with Python 3.10 and 3.14, ruff (blocking), mypy on `hooks/` (not blocking yet) and `verification_summary.py --check-ancestry VALIDATION.md`.
- `tools/git-hooks/pre-commit` runs `quick_check.py --staged`. It is off until you run `git config core.hooksPath tools/git-hooks`; on Linux or macOS also run `git update-index --chmod=+x tools/git-hooks/pre-commit` once.
- `verification_summary.py --run --write VALIDATION.md` refuses uncommitted changes; `--allow-dirty` records them as present.

## What is executable here

From the plugin root, run:

```powershell
python -X utf8 tools/validate.py
python -X utf8 -m unittest discover -s tests -p "test_*.py" -v
```

Python 3.10+ and Git are enough for the original/core tests; optional image-comparison tests skip when Pillow is unavailable; no package installation, API account or network is needed. The first command checks this repository's deliberately small metadata format, registration (the skills plugin.json lists), relative links, repeated paragraphs and the documented counts and versions; word ceilings and CONTEXT.md synonyms are advisory NOTE lines. It is not a general YAML/schema validator. `test_package_contract.py` lists the essential skills, hook registrations, LICENSE folders, renderer assets and key tests independently of the manifests, so a deletion that also edits a manifest still fails; a ticket that adds or removes one of them updates that list. The unit tests check those diagnostics, fixture isolation, all fixture variants, clean/failing baselines, synthetic mixed staging, and the read-only specialist checker. Checker tests cover complete/missing/duplicate/policy-mismatched skills, support files, baseline changes, and honest runtime-status reporting.

These are **package/tooling tests, not agent behavioral tests**. They cannot prove documentation-before-code ordering, question quality, approval compliance, code quality, or recovery. Those require actual host runs and inspection of their traces/files. See [SCENARIOS.md](SCENARIOS.md).

## Create an isolated scenario

```powershell
python -X utf8 tools/create_fixture.py --output "C:\Dev\workflow-case-01" --scenario clean
```

Use a fresh destination for each run. Available variants: `clean`, `approved`, `interrupted`, `mixed`, `owned`, `secret`, `baseline-failure`, `decision-gap`, `related-task`, `multiple-tasks`, `completed-task`, `answered-task`. The generator creates a local baseline commit inside the new synthetic repository and no remote; it refuses existing paths, paths inside this package and paths beneath another `.git` directory/file. It does not reset or clean an existing project. A failed creation may leave a partial new fixture; inspect it before manually removing it.

`.fixture-state.json` records the starting commit, staged diff, unstaged diff and status. It is local evaluation metadata, not the agent's handoff record. Preserve it to compare later ownership/staging effects. The secret scenario contains an unmistakably fake credential, never a real one. The intentionally partial/failing scenarios are not expected to have complete behavior or green tests.

## Run a candidate and a baseline fairly

For the current candidate, prepare and run fresh sessions as [docs/EVALUATION.md](../docs/EVALUATION.md) describes. Historical, 2.8.0-rc.1 to rc.4 only: the baseline was the supplied **post-hardening 2.8.0-rc.1 archive**, identified in docs/archive/CANDIDATE-REVIEW.md, and runs followed docs/archive/CLAUDE-TEST-PROMPT.txt; neither is current test authority. Load only one version per fresh session; do not mix a global copy, repository skill and session plugin.

Generate two copies of the same scenario. Hold the host/model version, permissions, prompt, fixture and specialist installation
constant. For 2.3.0, complete SETUP.md and confirm the relevant specialists are enabled.
Dependency-failure scenarios deliberately vary only the named capability. Run the same staged user replies. Save observed paths/commands, traces, final files and actual results in a private location outside the package or `.artifacts/`. Sanitize before sharing. Record model, host version, scenario, package version/hash, repetition, question rounds, authority violations, record ordering, recovery outcome, cleanup, and evidence freshness. Token/cost/runtime measurements are observations, not guessed scores.

Repeat critical scenarios and inspect errors such as usage exhaustion separately from behavior failures. A correct pause awaiting a required decision counts as success. Refusing to continue an already approved ordinary step does not. Do not substitute "the agent said it passed" for inspecting the code, documents and trace.

## Abrupt interruption test

Run a real task and terminate the host during discovery or implementation **without asking for a handoff first**. Keep its actual worktree. Start a fresh session/account with only the task-folder location and an explicit statement that the old session stopped. Confirm the new session reads and reconciles records before coding, identifies partial work, reuses scope approval and obtains fresh verification.

The `interrupted` fixture makes this scenario repeatable but does not replace a real hard-stop run. For another machine/cloud environment, transfer the actual working edits and records through an authorized method; a folder of plans alone cannot resume missing code.

## Optional Claude-native automation

On an installed CLI that supports it, inspect help and initialize a native suite in a separate candidate checkout:

```powershell
claude plugin eval --help
claude plugin eval init
claude plugin eval . --no-publish
```

The initialization is interactive and model-assisted; native runs consume account usage. Agree a budget before running them. Use the installed help to configure tools, model, run count and cost ceiling; grant only fixture access. Do not bypass host permission checks. `--no-publish` keeps the eval report local, not the model inference itself offline. Native cases and Anthropic skill-creator suites use different formats; this package does not mislabel its manual scenarios as either format. [Native eval documentation](https://code.claude.com/docs/en/plugin-evals)

Native with/without-plugin scores do not directly compare the old and new workflow versions. Run each version with the same suite and compare the corresponding plugin-enabled traces/results. Multi-turn approval and cross-session resumption still need staged or interactive tests, not a single final-response rubric.

## Rollout gate

Resolve unauthorized changes, unsafe staging, leaked evidence or false completion before piloting; high-risk failures are not averaged away by a good mean score. Review code simplicity with a human. Add a targeted regression case for each actual failure, then change the smallest relevant instruction rather than adding another generic warning.

Pilot with another teammate on the actual hosts and a cold handoff. Keep a working previous copy and record which version each pilot used. The candidate package version is 2.9.0-rc.2; publishing/tagging/pushing remains a human action, not a side effect of tests. The absence of live model results in this ZIP is stated in [VALIDATION.md](../VALIDATION.md).


## Retained visual and activation checks

The stdlib suite also tests report modes, requirement/evidence/task references, pending-decision and approval-state validation, escaped labels, source drift, paths, CLI behavior and overwrite refusal. These assertions do **not** prove semantic correspondence to code or authentic approval.

Before live tests merge the reviewed project routing block into the disposable project's applicable host instructions. Install the complete registered skill set of the version under test; the manifest is authoritative. Bundled specialists stay with the package; do not install duplicates. Do not install an external diagram skill for these tests. Add the plain-prompt cases at the end of SCENARIOS.md; do not prepend a skill command to those prompts. Inspect actual skill-load and code-read traces. Test inspection-only and conceptual negative cases separately.

An optional browser smoke runner uses already installed Python Playwright and a supplied Chromium executable:

```powershell
python -X utf8 tools/browser_smoke.py --browser "C:\Path\To\Chromium\chrome.exe" --output "C:\Dev\workflow-browser-results"
```

This does not install dependencies. Browser sandboxing remains enabled by default; an explicit `--no-sandbox` switch is available only for a trusted disposable container that requires it, not normal desktop use. It opens a fresh headless browser context offline and first attempts direct local-file navigation. If managed policy blocks it, the identical HTML is tested in a new content context and that limit is recorded. Checks cover default flow, node/diamond text fit, view selection, readable size, mobile entry centering, native scrolling/zoom/Fit, keyboard/mouse controls, evidence anchors, no-JavaScript navigation, inert malicious text and absence of approval controls/network requests. It can save screenshots and JSON results in a new directory. Desktop default-browser behavior still requires a separate manual check; managed browser policies may prohibit them. The actual renderer still produces a standalone file and needs no web server.

## Flowchart-specific regressions

`test_flowcharts.py` exercises schema-2 geometry, labelled decision exits, distinct
ports, crossing routes, label masks, overflow budgets, source/task traceability,
delivery-order agreement, source uncertainty disclosure and native start links.
Schema-1 HTML remains freshness-checkable; new schema-1 renders fail with migration
guidance. The renderer never infers feature flow from old row/column positions.

The approved visual direction is implemented in the local assets and documented in
`skills/codebase-map/FLOWCHART-DESIGN.md`. For live evaluation leave external diagram skills unavailable. Verify codebase-map
reads its bundled flowchart guide, uses the existing approved style, preserves grilling and
stops at approval. Do not grade a card layout or generic research/plan/code chart as a
passing feature flow. See E32–E37 in SCENARIOS.md.


## New in 2.3.0

[Live-host decision/task-reuse cases](behavioral/README.md) cover overlooked decisions, complete requests, partial answers, recommendation consent, related/ambiguous/completed task discovery, no-file explanations, interrupted work and missing grilling. Their JSON is evaluator-only; do not paste expected outcomes into agent prompts. No live model run is asserted by validating that JSON or constructing fixtures.

[Visual regression instructions](VISUAL-REGRESSION.md) describe read-only captures and exact screenshot comparisons. The original browser smoke suite remains for geometry, semantics represented by fixtures and interaction checks. Screenshot references preserve prior styling; they are not proof of pixel perfection on other devices. No new dependency is installed by either tool.

## Global policy setup and retention checks (2.5.0)

`test_global_policy.py` uses disposable user homes to test preview/check no-write behavior, idempotent merges, override selection, CRLF/BOM preservation, custom profiles, modified policy refusal, symlink/junction boundary checks, hardlinks, concurrent edits and untouched project artifacts. The helper is not a filesystem cleaner. Linux filesystem checks are not evidence of Windows junction or native ACL behavior; test the actual target environment before deployment.

B15–B29 in the live-host suite (B25–B28: the offer model's minimal offer, one-ticket offer, report only on html-first, and deliver's `unknown`; B29: a fully specified one-ticket request still gets its offer through workflow-specify, found by T26 live run r20) cover policy loading outside workflow, safe reruns/concurrency, required captures, producer retention limits, ownership and delivery preservation. They are authored but NOT RUN. Existing browser output directories remain isolated for safety: use an owned child under one task parent, retain necessary proof, and clean eligible temporary captures after inspection instead of creating an unrelated root each time.

## Record history and backward compatibility (2.6.0)

`test_record_context.py` checks additive schema-2 fields, distinct progress states, no approval-request bypass, original-file preservation, exact aliases, missing historical review descriptions, owner-removed outcomes, escaped input and legacy fixtures. It checks the data/renderer and instruction contracts, not whether a host model follows them. H01–H07 in behavioral/cases.json exercise actual-agent record handling; they remain NOT_RUN until observed.

The old pending example and historic task records are intentionally unchanged. The new task-overview example uses the same graph geometry with an optional sourced checkpoint/revision log. Inspect both desktop and mobile, the closed/open history disclosure and source links. Do not refresh approved visual baselines merely because a status section was added.


## Offer model and package redesign (2.9.0-rc.1)

New test files: `test_approval_hook.py` (the offer checker), `test_offers.py`, `test_settings.py`, `test_shadow_comparison.py`, `test_session_failures.py`, `test_required_reads.py`, `test_flows.py`, `test_rules_pass.py`, `test_package_contract.py`, `test_completion_check.py` (`completion_check.py` baseline, snapshot and check), `test_cutover.py` (no stale text, the registered hook, the legacy route, rollback to rc.39, and `ReleaseNotes`: the current CHANGELOG entry names the removed hooks and the three new skills), `test_new_skills.py`, `test_interrogate_snapshot.py` and `test_stage_candidate.py`. `test_plain_reply_hook.py`, `test_phase_reads_hook.py` and `test_truncated_read_hook.py` are removed with their hooks; docs/RULE-CONTRACTS.md "Removed with their hooks" maps their checks.

One limit was loosened on purpose: `test_engineering_rules.py` lets CORE.md grow from 650 to 710 words, because T11 added the required comment rules (CORE went from 649 to 702 words). Version pins were retargeted for the release: `rules_version` 1.8.8 → 1.9.0 in `test_rules.py` and `test_engineering_rules.py`; the `candidate_version` of the four live-case files under `behavioral/` 2.8.0-rc.39 → 2.9.0-rc.1 (the tests compare it with plugin.json). `test_global_policy.py` reads the policy revision from `global_policy.py`, now 2.9.0.

## Workflow redesign (2.9.0 candidate)

Task `docs/plans/2026-11-15-workflow-redesign`. `test_session_failures.py` replays the owner's session failures (report waiver, unnumbered plan, task switch on a commit, small changes across sessions and with a new test file) with a guard test per relief. `test_required_reads.py` covers the one required-read parser and `paths=` scoping. `test_flows.py` checks the recipe index (`skills/workflow/flows/`): rows and files match, frontmatter, registered `uses`, and the labelled prompts and behavioural cases in `behavioral/flows.json`, which are observed host runs (NOT_RUN until run). `test_package_contract.py` is the independent package list. `test_docs_consistency.py` covers `verification_summary.py` exit status, tree identity and `--check`. `test_settings.py` covers the machine CSS switch, `test_offers.py` the offer record and `test_approval_hook.py` the offer checker (presentation, answers, history across sessions, CSS, settings). `test_shadow_comparison.py` runs each scenario through both the offer checker and phase_gate and compares the outcomes with its expected table; every difference is classified (`SHADOW_PRINT=1` prints the pairs).

## Bold approvals and one-run validation (2.8.0-rc.39)

`test_gate_regressions.EmphasisedAnswers` checks that a typed answer in bold or italics matches its quote, that other words still do not, and that the install check still reads the plain words. `test_docs_consistency.test_one_run_brings_validation_to_a_new_version` runs `tools/verification_summary.py` on a stand-in project whose validator fails while VALIDATION.md names the old version.

## Approval gate checks (2.8.0-rc.38)

`test_gate_notes.py` (`StyleNotes`) feeds `hooks/phase_gate.py` a PostToolUse event and checks the styling and small-change notes: a note when an edit adds a style cue or stylesheet rule to an application file, none for Markdown, test files or unchanged styles, and a timing case for very long texts. New classes in `test_gate_regressions.py`: `CheckpointHeadingRegressions` (any "Current checkpoint" heading), `AgreementGateRegressions` (writes wait for the Agreement line on two-gate tasks), `BulkArtifactDeletes` (`git clean` and bulk deletes of `.artifacts`, also inside `bash -c` and `powershell -Command`) and `LinkedWorktreeCopies` (the refusal names a differing PLAN copy). `AltinstarRegressions` gains two pins: requirement IDs such as "D4-R6" are not revisions, and a report named only in an answered approval question counts as presented. The `task` helper in `test_phase_gate_hook.py` adds a default `Agreement (gate one): agreed` line to a two-gate task without one. These tests use synthetic transcripts. They do not show how a live host records a session.

## Blast radius and the Unslop check (task 2026-11-17-pstack-blast-radius-unslop)

`test_new_skills.py` checks code-review step 4b and `skills/blast-radius/BLAST-RADIUS.md` (`BlastRadiusMethod`: every part of the method, no multi-model step, no source name, the full MIT licence text) and every planning and routing point (`BlastRadiusRouting`). Its `pointer_targets` resolves each code-form pointer to `skills/blast-radius/BLAST-RADIUS.md` from the folder of the file that holds it, because `tools/validate.py` checks Markdown links only. `test_flows.py` checks that every playbook except new-project names the method at its step, and that the `blast_radius_cases` in `behavioral/flows.json` are live-host NOT_RUN. `test_simple_english.py` checks the Unslop tells (numbered, overlaps that only name their rule, Unslop 24 not adopted), the WRITING.md Unslop section before the cold-reader check, the pointers from deliver, specify, code-review, docs-tests and writing-for-agents, `UNSLOP.LICENSE`, and case B30 in `behavioral/cases.json`. `test_owned_skills.py` adds the new source names to the no-source rule and checks that the credits name both licence files without adding a credited skill. These checks prove the text says it, not that an agent follows it. B30 and the BR-* cases stay NOT_RUN until an observed host run.

## One writing rule set and plain owner questions (task 2026-11-17-plain-owner-questions)

Run every check of this task with one command:

```
cd tests && python -X utf8 -m unittest test_simple_english test_writing_mentions test_owner_questions test_task_report test_spar test_offers
```

It runs `test_simple_english.py` (WRITING.md is the only owner of the common rules, its Unslop scope, word swaps and contractions as suggestions, the Plain-mode CHECK), `test_writing_mentions.py` (no line points at the old Simple English file for a moved rule; the places that write for a person all point to WRITING.md), `test_owner_questions.py` (a question or offer leads with its meaning and keeps codes as references; rewrite requests; the lightweight safety line), `test_task_report.py` (a contraction and "ensure" are notes, not problems) and `test_spar.py` (the start card's budget) and `test_offers.py` (new offers open with "What you are asked to approve"; format 2 offers render as before). Each negative fixture there fails when the rule it guards is undone. These checks prove the text and the scripts, not that an agent follows them; the live checks in the task's PLAN (R10) do that.

## User commands: interrogate, no-comments, wait-what (2.9.0)

`test_new_skills.py` checks that the three are registered and user-only (in both `SKILL.md` and `agents/openai.yaml`), each contract of REDESIGN §3.8–3.10, code-review's comment, reader-load and blast-radius checks, links that stay inside each skill folder, and no repeated paragraph with CORE. `test_interrogate_snapshot.py` runs `skills/interrogate/scripts/snapshot.py` on temporary Git repositories: a stable id that covers edits, deletions and untracked files; a copy that is byte-equal under `core.autocrlf=true` and leaves the target's `.git` untouched; `fill` of an existing host checkout and its refusals; a link or junction in the checkout replaced, never followed (an outside sentinel stays untouched); the stale check. The phrase checks prove the text says it, not that an agent follows it. That needs an observed run (FINDINGS, T23).

## /spar (2.9.0-rc.3 candidate)

`test_spar.py` checks that `/spar` is registered and user-only, that the workflow names it without running it, and that the skill text (SKILL.md, T3.md, SPAR-FILE.md) states each rule of agreement 6 (docs/plans/2026-11-17-spar-skill, R31-R40: rebuilt around SPAR.md) and of the later reworks below. `tests/behavioral/spar.json` holds its live process scenarios: each stages a situation (a real idea, a direction-changing owner question, a labelled synthesis, a spent budget, one model only, cancel, the handoff, the SPAR.md structure) and lists the process to observe, never a prescribed answer; results from earlier designs are kept under `history`. They run only live; until then they stay `NOT_RUN`, and a recorded result names its evidence and the candidate it ran on. `test_settings.py` covers the default depth.

`OwnerInTheLoop` (task docs/plans/2026-11-17-spar-owner-in-loop, R1-R8) checks that the owner decides and judges: no launch waits on an open owner choice, the brief-shaping choices are asked on the start card, the checkpoints after the openings, for each owner choice and for the verdict are shown before their question, owner decisions bind while owner opinions can be challenged, and "agreed" needs both debaters and the owner.

`SparRework` (task docs/plans/2026-11-20-spar-rework, R1-R9) checks the rework:
- agreement on ideas: per decision point, both debaters' lines quoted, and "both debaters agree" only on identical point text with no extra condition;
- no exact-text acceptance and no synthesis brief;
- one start card with the success criteria; the frame as a receipt; the owner choices asked together at the pause after the openings;
- an evidence step, and owner claims marked "not yet checked" from the first exchange on;
- the single-model warning and the debater line;
- a conclusion that never claims the owner's agreement before the verdict.

The new `behavioral/spar.json` cases (incompatible agree, a restatement at the last exchange, a failed send before a question, an unchecked owner claim, single-model helpers) are NOT_RUN until observed. The earlier until-agreement and owner-checkpoints results stay under `history`. Size limits follow the sizes reached: SKILL.md 1740 (1700 before the output read), T3.md 1100, SPAR-FILE.md 760 words. The kept rules are pinned word for word, so the rework stayed near its old size.

`test_simple_english.test_a_label_follows_its_meaning_in_every_owner_message` checks WRITING.md "Chat replies" rule 7, its fixed example and grilling's pointer to it.

## Owned skills (2.8.0-rc.37)

`test_owned_skills.py` checks that each formerly copied skill that still ships is registered and keeps its `LICENSE`, that the archived ones (implement-spec, retro, simple-english) are unregistered with their licences in place, that the phase skills load their sibling skills, and that no file under `skills/` names where a skill came from. It also covers `tools/digest_sessions.py` (formerly retro's script). The pattern list of source names sits in the test; a mention in a form the list does not cover passes unnoticed.

## Rules readiness (2.7 candidate)

`test_rules.py` validates the declared gate states, bounded exceptions, setup-only consent, stale inputs, root/scope/host/branch changes, missing/corrupt modules, no-write inspection and global reference merges. These checks are not model behavioural results or a permission system. The candidate adds one central library and no per-project copy.

Use [the 40-case matrix](behavioral/RULES-READINESS.md) for actual host runs. Keep its expectations outside the agent context. All results remain NOT_RUN until execution is observed. Preserve valid old rules, approval/history, test artifacts and the separately maintained global artifact policy.

## Engineering rules and version facts (2.7.0-rc.3)

The new `test_version_facts.py` exercises real read-only file inspection, scoped lock observations, version ambiguity, unsafe inputs and no project execution. `test_engineering_rules.py` checks library routing/content contracts and additional version-input freshness. Content assertions are not model-behaviour evidence.

[Engineering scenarios](behavioral/engineering-rules.json) add thirty baseline/candidate cases. They remain NOT_RUN until actual host executions are reviewed. Do not feed expected outcomes to the agent. Verify that selected guidance changes the result without gratuitous questions, new reports, wrappers or unrelated cleanup.

## UI-design integration

Install all local skills of the version under test (all 21 registered in the package manifest), then run the [UI acceptance cases](behavioral/UI-DESIGN.md) using [their scenario data](behavioral/ui-design.json). They are NOT RUN until observed in actual hosts. `test_ui_design.py` covers read-only diff parsing, styling and markup cues, malformed/partial inputs, legitimate semantic changes, no-write/no-approval behaviour and local route contracts. These mechanical assertions do not prove a model follows the policy.

## Rules audit and design kit

Read [RULES-AUDIT-KIT.md](behavioral/RULES-AUDIT-KIT.md) for the new live-host cases. The installation/catalogue tests operate on temporary synthetic files. They establish parsing, scope/freshness, readonly and error behaviour, not actual designer acceptance, successful host loading or completeness of an application audit.

## rc.6 additive screen-flow testing

`test_screen_flow.py` covers optional schema validation, approval/source distinctions, screenshot inputs, inert text, preserved full-report sections, extra-file auditing and policy integration. `tools/ui_browser_smoke.py` exercises the actual view in an offline browser. Neither substitutes for a live Claude/Codex acceptance test or real project-kit signoff.

Live UI report cases: [UI-SCREEN-FLOW.md](behavioral/UI-SCREEN-FLOW.md). These fourteen cases are authored acceptance scenarios, not executed model tests.

## rc.7 strict kit reuse

`test_strict_kit.py` covers exact item/variant/state/composition references, changed/deleted sources, scope, stale capture inputs, legacy-mode rejection, preserved report assets and snapshot history. `test_kit_index.py` checks the optional read-only local index adapter. `tools/kit_browser_smoke.py` checks real renderer output and element links using synthetic source/capture fixtures, not a real project kit. The strict live-host matrix is [STRICT-KIT.md](behavioral/STRICT-KIT.md); all 26 cases are NOT RUN. Old live UI case expectations that permitted raw markup/design-authoring have been deliberately superseded; no agent runs are invented.

## Modular phases and central report (2.8.0-rc.1)

`test_task_report.py` exercises the optional `task_report` content through the renderer's public interface: sourced sections, per-ticket specifications, agreement authority kept separate from implementation approval, check and acceptance-result consistency, unknown keys in the new objects, escaping, partial delivery, and no new sections for inputs without the object. The validator now requires the twelve registered skills and their word budgets. These checks cover the renderer and package structure, not whether an agent follows the phase skills.

Agent behavior for the four phase skills needs actual sessions: a request with a missing requirement reaching clarify, each phase skill invoked directly without its prerequisite, separate gate-one and gate-two responses including a refusal and a scope change, a dependent multi-ticket execution with ticket and whole-feature reviews, an interruption between gates, a missing specialist, and a delivery with an unverified item. Compare with the `9daf507` baseline on the same prompts. Record which skill copies actually loaded. Results are recorded in [VALIDATION.md](../VALIDATION.md) once observed; until then they are NOT RUN.


## Offer visibility (task docs/plans/2026-11-19-offer-visibility)

`test_approval_hook.OfferVisibility` checks that a hand-edited offer file stops only itself, never the good offers beside it, and that the refusal names it; that a refusal lists the session's own task first, then other tasks newest first; and the reasons for an approve click on a question that didn't carry the offer and for a question whose text differs from the printed offer. These use synthetic transcripts, not a live host.

## Workflow speed (task docs/plans/2026-11-19-workflow-speed)

New test files:
- `test_hook_speed.py` runs `hooks/approval.py` as the host does. `DecisionsStayTheSame` pins the decision for each kind of call (read-only shell, redirects, Git writes, edits inside and outside the offer, MCP writes, the CSS switch, installs, worktree changes, deriving, a stop). `ReadOnlyCallsSkipTheTranscript` checks that a call that writes nothing never reads the conversation. `IncrementalParse` checks that the cached parse gives the same events as a full parse after appends, that a rewritten transcript or a damaged cache starts a full parse, that an unwritable cache only costs time, and that the offer files are checked again at every call. `ReadOnlyFastPath` checks which commands take the fast path and that both paths decide alike. `ReadOnlyTiming` checks that a read-only call on a 20k-event transcript costs less than 50 ms more than on a 1k-event one. That timing depends on the machine.
- `test_measure_speed.py` runs `tools/measure_speed.py`: the JSON keys, each file counted once, and the bug path before code.

New classes and tests in existing files:
- `test_approval_hook.py`: `LightweightOffer` (the two-answer question, a typed approve, "Change something", a three-answer offer keeps its answers) and `TypedAnswerLabels` (a typed "Approve from this summary" after an offer shown as text approves it, the other labels approve nothing, every refusal stays, and a label answers only a presentation in its own session). One more test checks that the `--question` form printed as text is a presentation. `HooqdGitCommitReplay` (T9) replays the owner's Hooqd report step by step: a refused git commit or MCP tool names the offer that lists it and the real reason (offer sent through a message tool, a rearranged presentation, "/approve N" with more text), says how to present it, names the current offer after a revision, and only the question-tool presentation approves.
- `test_gate_notes.py` `AfterCallHook`: the registered after-call hook keeps its output, and an event that can produce no output exits before the heavy imports.
- `test_flows.py`: recipe steps are short labelled lines ready for the todo list, and `ExecutionTests` checks the todo copy, the opening bar line of every brief and a fresh worker for each ticket.
- `test_offers.py` `LightweightOffers`: old offers keep their hash, `lightweight` is true or false, switching it is a new offer, and the short message asks *Approve* or *Change something* and leaves out only empty sections.
- `test_package_contract.py`: the after-call hook keeps Read in its matcher (legacy report fingerprints).

`tools/measure_speed.py` measures words read, hook process time and owner stops. Run it on a tree before and after a change, with the same options, and compare the two JSON files:

```
python -X utf8 -I tools/measure_speed.py --root <baseline tree> --json > .artifacts/<task>/baseline.json
python -X utf8 -I tools/measure_speed.py --json > .artifacts/<task>/candidate.json
```

`--sizes` sets the transcript lengths (default 1000,5000,20000) and `--repeat` the timed runs per size (default 5, the median is reported). Without `--json` it prints one line per measurement. The baseline tree can be a `git archive` extract.

Run these tests with discover from the repository root. The dotted form `python -m unittest tests.test_hook_speed` does not import, because `tests/` is not a package:

```
python -X utf8 -m unittest discover -s tests -p "test_hook_speed.py"
```

## Host messages, refusal reasons and offer commands (task docs/plans/2026-11-24-approval-hook-fixes)

`test_approval_hook.py`, from a workflow-paperclip session: `OfferStates` checks that T3's real delegated-result shape (`… in child thread … [completed]:`), its restart notes and context handoffs never narrow an approval, that an owner's words after `User message:` inside them still count, and that a task notification or a question answer never narrows one. `ProtectedOperations` checks that read-only `record.py offer` commands pass with record.py in a variable and output redirected outside the project, that `offer derive` keeps its parent check through a variable and is refused when its folder or parent can't be read, and that an offer command never changes the legacy gate's current task. `OfferVisibility` checks that a refusal leads with the live offer's reason and leaves superseded and revoked offers out. Synthetic transcripts with the real message shapes, not a live host.

## Screen change without task_report (task docs/plans/2026-12-05-retro-ui-kit-gate)

`test_task_report.ScreenChangeTests`: an approval-ready review without `task_report` must declare top-level `screen_change`, `visible` needs the application screen diagram, a draft may leave it out, and a second copy beside `task_report` is refused. Targeted run: `python -X utf8 -m unittest tests.test_task_report tests.test_reports tests.test_record_context tests.test_screen_flow`.

## Agent messages and placement (task docs/plans/2026-11-27-retro-fixes)

`test_approval_hook.py`: `OfferStates` checks that a message with T3's agent-sent marker never approves, narrows, withdraws or pauses an offer, while the owner quoting the marker later still speaks, and that narrowing words in fenced code or `>` quotes do not narrow an approval. `ApprovalsStayInTheirWorktree` checks the commands that write nothing here (`sh -n`, `2>$null`, `adb shell`, a commit message, a quoted record.py heredoc), the heredocs, substitutions and chained commands that stay refused, and the exact `run:` operation. `ProtectedOperations` checks that a PHP console signature is not a CSS custom property. `test_offers.FolderPaths` covers a folder entry covering the folder itself, `test_open_items.py` the missing completion baseline warning, and `test_duplicate_skills_hook.py` the missing machine files note. Synthetic transcripts, not a live host.

## Output read and cited sources (task docs/plans/2026-11-24-reviewer-output-and-sources)

`test_reader_and_sources.py` checks that AUDIT.md "Output read" and WRITING.md "Cited sources" state their rules, that no other skill file repeats them, that each skill that uses one points to it (code-review and plan-review before their own reviews, spar also to checkpoint (a)), and that both spar briefs carry the source line. B31 and B32 in `behavioral/cases.json` stay NOT_RUN until an observed host run. These checks prove the text says it, not that an agent follows it.

## verify-app and reproduce-bug (task docs/plans/2026-11-18-bug-reproducer)

`test_verify_skills.py` checks the two skills' text: verify-app's sections for the generated verify skill, the nine-step setup check, the map-check outcomes clean, changed and blocked, the guide's two parts (adding a screen, adding a job), the feature-map template and the guard template (refusal before the browser, blocked and logged requests, the login only from its file, the settings keys); reproduce-bug's input and one-question rule, fail-closed checks, twice with a reset, the read-only state check and second look, the fix check with its baseline, the worktree and link rules, no fix step, and exactly its five outcomes. It also checks that layer 1 holds no job words, that neither skill names its source or a company outside its LICENSE, the MIT licence and Codex card in each, and links that stay inside each folder. `test_package_contract.py` lists both as registered and licensed. The guard is TypeScript and this package has no Node runner, so it is proven live in an app (the task's T4); these checks prove the text says it, not that an agent follows it.

## Documented states, review snapshots, offer extension and worktree refusals (task docs/plans/2026-12-05-retro-bare-skin-session, R1 to R4)

`test_retro_bare_skin_fixes.py`, each case built from the bare-skin session's real text: a ticket whose Status is `Implemented — verification pending` (any dash or capital) ticks and its overview row follows, and `open_items.py` lists it as IMPLEMENTED, VERIFICATION PENDING, while an outstanding human check or words after the state name still refuse; `record.py append` and `new` print a note when a review line names an S-ID with no snapshot or is not in the form `completion_check.py` reads, and stay quiet for a snapshotted review in that form; `record.py offer extend` adds entries (and delegation when the offer delegated all its files) and refuses additions that add nothing or are not additions, `offer revise` keeps or drops the earlier delegable paths, format 5 opens a revision with "Changed since offer #N" and shows "All allowed files.", format 4 text is unchanged, and an extended offer is approved only through its own presentation and answer; in a repository with a merged worktree under `.claude/worktrees/`, the session's sed command passes because a comma-less brace is not a wildcard, while real wildcards (also inside sed or grep text, by the owner's decision), brace lists and sed scripts that write or run commands still refuse, and both worktree refusals name the other worktrees (branch, merged, folder missing) and any top-level linked folder, with the advice to remove it as a link before `git worktree remove` (a real junction or symlink fixture whose target stays untouched; on Windows also without `os.path.isjunction`, as Python 3.10 and 3.11 run).

## Baseline renewal, tick reasons and record numbers (task docs/plans/2026-11-28-retro-frigate-session, R5, R6, R11)

`test_retro_frigate_fixes.py`: `completion_check.py rebaseline` after a task moved to a newer main commit (an explicit commit, the `merge-base HEAD origin/main` default, refusals), with the earlier snapshot and review still covering the task's change; its refusal of a commit that is not an ancestor of HEAD. Any base refuses while a path the old base counted would drop out, lists it, and accepts it only when named with `--drop <path>`, reviewed or not: a passed review line, a fenced example review line (the third audit's case) and a passed review of a file restored to an older main commit's bytes each still need `--drop`; a name that drops nothing is refused. A path left out at the first baseline whose bytes now equal the new base's drops too: a restored file refuses until named, and an owner's edit in the main checkout that is clean in the worktree is listed, then removed from `dirty` once named with `--drop`, after which `check` is clean. The dropped paths and the date are kept under `rebased`. `record.py tick` accepting "15 passed, 0 failed", "0 failed", "0 failed." and "0 failed; 3 skipped", still refusing "failed: <what>", "2 failed", "2.0 failed", "test case 0 failed: login" and "0 failed with exit code 1", and quoting the matched word with its line; `record.py append` turning `- V?` and `- S?` bullets into the next free numbers, after reserving the explicit IDs of the record and of the same append; text with a code fence (``` or ~~~, also after a list marker) keeps every placeholder as written and says so in one line.

## Hook hardening, faster checks and one evidence rule (2.16.0)

These cover CHANGELOG 2.16.0. The approval, phase-gate and gate-regression tests now decide in-process (`hook_harness`, `run_gate`) with a few `*AsProcess` smoke tests each; set `WORKFLOW_AXA_TEST_HOOK_PROCESS=1` to run every hook test as a real process. `test_hook_library.py` checks the `hooks/lib` layout and annotations. `test_shell_differential.py` is now the slowest module (it runs about 340 real shell commands).

Hook behaviour:
- `test_bypass_corpus.py`: each bypass the 2026-12 hook audit found, as a command or path form that must be refused in a workflow session without an approved offer (unplaced writes, Windows path spellings such as `\\?\` and `\\localhost\C$`, owner-only commands), and harmless commands that must stay allowed.
- `test_shell_differential.py`: generates shell commands from fixed seeds, runs each in a throwaway project with a real Git Bash or PowerShell, and checks that every changed path was predicted by the checker or the command was refused. Each half skips when its shell is not found.
- `test_parser_properties.py`: property tests with fixed seeds: the hook's fast read-only path never allows a command the full checker refuses, and the parsers never raise on random text.
- `test_hook_runtime.py`: the legacy route refuses on a crash, a timeout or an unreadable answer; a malformed or forged cache entry is rebuilt from the transcript; refusals and errors reach the hook log, and session start names them. Its timing checks compare ratios on long input, not absolute seconds, so a slow machine does not fail them.
- `test_hook_inprocess.py` with `tests/hook_harness.py`: the in-process run of `hooks/approval.py` gives the same decision and refusal text as the process the host starts, so other tests can use the faster in-process run.
- `test_rule_enforcement.py`: read-only skills (plan-review, interrogate, spar, wait-what) and the Inspect route, `record.py offer create` refusing without a recorded agreement, and the `completion_check.py` test-weakening warning (listed, exit code unchanged).
- `test_transcript_replay.py` with `tests/fixtures/transcripts/`: real conversation shapes (typed and bold approvals, pauses, withdrawals, agent-sent messages). A case with a `known_bug` field is an expected failure until the hook is fixed; its test name says so.

Offers and records:
- `test_offer_transitions.py`: every (state, event) pair of the offer lifecycle table in `offers.py` against a matrix written in the test, and the state list in docs/RULE-CONTRACTS.md.
- `test_offer_model.py` with `tests/model/`: reference models of approval and offer scope, searched exhaustively within bounds and compared with the real code; each disagreement found was a bug, fixed and kept as a test. `docs/formal/OfferScope.tla` describes the same model; it has not been run with TLC (the jar is not installed).
- `test_record_safety.py`: parallel record writes share `skills/workflow/scripts/task_lock.py`. The earlier intermittent lock failure is fixed (20 of 20 runs passed).
- `test_baseline_state.py`: `WORKFLOW_AXA_TOOL_VERSIONS` replaces the detected tool versions.

Tooling and documents:
- `test_static_checks.py`: the new `validate.py` checks (code cited by name, owner key phrases, owners outside task records, existing paths, archive banners, import boundaries and `CROSS_LOADS`), each with a passing and a failing fixture, then all of them on this repository.
- `test_quick_check.py`: how `quick_check.py` selects modules and how `run_shards.py` splits, runs and adds them up, on synthetic packages plus one small real run.
- `test_docs_consistency.py`: `verification_summary.py` `--allow-dirty`, `--check-ancestry` and the split of behaviour tests from text-contract tests.
- `tests/budgets.json` with `tests/budgets.py`: every word budget, with its limit, the rule it protects and why.

Live cases and their results:
- `tools/grade_trace.py` holds the case schema and `result_problems()`, the one rule for a recorded result: any result other than NOT_RUN names the candidate it ran on and evidence that names `docs/plans/<task>` and cites O or V lines found in that task's FINDINGS.md. `tests/live_results.py` re-exports it for the skill suites; `test_behavioral_cases.py`, `test_spar.py` and `test_eval_harness.py` use it too. A recorded result with that evidence passes; NOT_RUN is not required.
- `test_eval_harness.py` with `tests/fixtures/eval-traces/`: `grade_trace.py` on synthetic traces, and `tools/run_evals.py` against a fake `claude` only. `run_evals.py` is a dry run by default and needs `--total-budget-usd` for `--live`.
- `behavioral/cases.json` uses schema 2 (`trace_checks`, `rubric`; [SCHEMA.md](behavioral/SCHEMA.md)); B33 to B45 are new and NOT_RUN.

## Optional tracking tests (task 2026-12-21-auto-time-and-task-logging)

All of these use fakes: a local HTTP server stands in for Clockify and for Salt's MCP endpoint, and the engine tests use in-memory fakes. No real Clockify or Salt call is made, so what the real services answer is UNTESTED. Each hook change is also run the way the host starts it: `python -X utf8 -I hooks/tracker.py`, JSON on stdin, `WORKFLOW_AXA_HOME` in a temporary folder.

- `test_tracking_settings.py`: the `tracking` part of the settings, the `settings.py tracking …` commands, and their refusal for agents.
- `test_tracker_clockify.py`: the Clockify client and the timer engine (entries, idle splits, no overlap, backoff, secrets kept out of state and logs).
- `test_tracker_process.py`: the hook as the host starts it, per event, with the fake server.
- `test_tracker_ask.py`: ask mode, the offer naming `track clockify` or `track salt`, and the folder question.
- `test_tracker_modes.py`: `follow` and `single`, parallel sessions and folder sessions.
- `test_tracker_salt.py`: the Salt client and the card steps (find before create, status, `Done when:`, failures).
- `test_tracker_check.py`: `--check`, `--projects` and `--find-board`, all read-only.
- `test_tracker_match.py`: folder-to-project and card-title matching.
- `test_tracker_reminder.py`: the session-start reminder.
- `test_tracker_report.py`: `--report yesterday|today` and its hour arithmetic.

Package contract changes for the new skill are in `test_package_contract.py`, `test_duplicate_skills_hook.py` and `test_ui_design.py` (counts and registration).

`pyproject.toml` configures ruff, mypy and mutmut. mutmut edits files in place: run it only in a throwaway checkout.

## Routing comparisons

Use the paired cases in `behavioral/routing.json` as a manual protocol in a source checkout. Run `test_workflow_routing.py` for offline structure only. Live cases are NOT_RUN until separately authorized. Reserve a usage cap before paid runs. Keep expected outcomes hidden from the operator under test. Compare identical inputs and revisions across hosts, varying only the named condition. Record observed commands, first useful route, unnecessary reads, repeated questions, missed decisions and any premature writes. Score both correct and unnecessary activation. A changed approval boundary is a failure even if the task finishes faster.
