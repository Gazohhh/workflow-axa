# Changelog

## Unreleased — Optional Clockify and Salt tracking

- New optional tracker hook (`hooks/tracker.py`, helpers in `hooks/tracker_lib/`). It records your working time in Clockify and keeps one Salt card per workflow task in step with the task. Nothing is connected by default; with no `tracking` settings it does nothing.
- New user-only skill `/workflow-axa:track`: an interview that connects the services with read-only checks (`--check`, `--projects`, `--find-board`), plus a morning brief and an end-of-day recap from Clockify (`--report yesterday|today`). It prints the owner-only `settings.py tracking …` commands and never runs them.
- Modes: `ask` (the task's approved offer names `track clockify` or `track salt`, or you answer the folder question for a session with no task) or `auto`; Clockify `follow` (one timer that switches to your latest prompt's task) or `single` (one timer named after every active task). Entries never overlap; idle gaps over 20 minutes split a task's time.
- A new session starts with a short reminder of your active tasks, time worked and any running Clockify timer.
- The Stop hook is now registered for the tracker: in `ask` mode with no task it asks the folder question once. The approval hook reserves `settings.py tracking …` and the tracker's state folder for you.
- Keys stay in environment variables (`CLOCKIFY_API_KEY`, `WORKFLOW_AXA_SALT_URL`, `WORKFLOW_AXA_SALT_TOKEN`); no file written by the package holds them.
- Tested against fakes only. No real Clockify or Salt call has been made; the Salt tool shapes are unproven until the owner runs the live checks.

## 2.23.0 — Workflow routing and skill discovery (2026-12-22)

- Nested specialist calls preserve read-only review restrictions. An explicit Workflow or phase transition still requires normal implementation approval.
- Clarify reuses terminology and measurement methods when needed. Reframe and Sharpen remain separate commands.
- Live bug reports use the project's verification guide. Missing or conflicting guides stop the live check.
- The README now routes readers by goal and host. The skill directory covers all 27 skills, and Rule Maker distinguishes five modes.
- Added regression checks for handoffs and directory consistency, plus paired cases for host evaluation.

## 2.22.0 — Sharpen (2026-12-21)

- Use `/sharpen` to identify missing expert practice, raw evidence, concrete methods and an independent check. It returns a rewritten prompt in chat. Combine it with `/reframe` for terminology first.
- The prompt asks the executing agent to prototype testable choices and recommend an option from observations. Product preferences stay with the owner.
- Clarify reuses the method when success is hard to measure. Routine fixes skip it. Grilling and approval requirements remain unchanged.
- The Claude Code approval hook treats standalone Sharpen as read-only, including task records.

## 2.21.0 — Workflow approvals, handoffs and recovery (2026-12-20)

- Include supporting tests and checks in the first approval request. Uncovered paths and changed outcomes still require permission. Grilling remains part of clarification.
- Show the current plan version, decision, outstanding evidence and next action together. Keep earlier decisions and approval identifiers intact.
- Prioritize ready work by pending dependents within the approved maximum of two workers. Inspect expired reservations with `swarm.py recover` before releasing them. Recovery never releases a writer automatically.
- Add a local Python and hook registration check. Verify live enforcement separately. See [upgrade guidance](UPGRADE.md).
- Two Claude Code refusal checks passed on 2.20.0 and the pre-release development snapshot labelled 2.20.1. The final 2.21.0 archive has no live host results yet. End-to-end speed remains unmeasured.

## 2.20.1 — Hook type fixes (2026-12-16)

- Resolve 77 mypy findings in the hooks and make the hook type check mandatory in CI. Add a regression test for missing read-evidence loaders.

## 2.20.0 — Workflow evolution (2026-12-16)

- Add Blast Radius, Retro, Reframe and Formal Verify. Scope approval revisions by requirement and coordinate up to two explicitly authorized workers. Read legacy checkpoints and offers.

## 2.19.0 — Automatic rule maintenance (2026-12-12)

- Review changed project instructions and newer shared guidance at workflow startup. Group relevant changes into one proposal.
- Remember reviewed inputs locally where permitted. Preserve existing project requirements, explicit approval and readiness checks.
- Includes rules 1.11.0. See [UPGRADE.md](UPGRADE.md).

## 2.18.0 — Verification by impact (2026-12-12)

- Select development checks from affected behavior. Separate release gates, estimate expensive checks and run independent jobs concurrently when safe.
- Compare deterministic inputs before reusing verified evidence. Keep failed, uncertain and mandatory checks visible.
- Includes rules 1.10.0 and guidance for new project rules. See [UPGRADE.md](UPGRADE.md).

## 2.17.0 — Fewer repeated approvals and reviews (2026-12-12)

- An approved install can survive an unrelated reply and a verified resume. The hook checks the task, command, root and dependency inputs again. Install permission can be withdrawn independently.
- Revised offers can show changes since a verified decision. Without that evidence the owner sees the complete scope again. Existing presentations retain their original format.
- Fast, Standard and Strict reviews scale with risk. The workflow groups owner decisions, includes foreseeable supporting files and batches progress updates.
- The offline trace grader reports approval prompts, record and reviewer calls, and timing and token counts when available. Live savings remain unmeasured.
- Includes rules 1.9.2. See [UPGRADE.md](UPGRADE.md) for installation and recovery.

## 2.16.0 — hook hardening, faster checks, CI and one evidence rule (2026-12-10)

**Hook library.** The hooks' parsing now lives in `hooks/lib/` (`types`, `commands`, `shell`, `paths`, `state`, `transcript`, `session`, `checks`): one tokenizer that returns typed segments, one command table, one path check. `approval.py` no longer loads `phase_gate.py`; only `run_legacy` starts it as a separate process. `phase_gate.py` shrinks from about 3800 to about 1240 lines. In `approval.py`, `covers` is now `offer_covers`, `report_check` is `report_shown_check` and `deny` is `refuse`. Command lists only grew (PowerShell aliases, `zsh`, `cmd`, `deno`, `bun`, `php` as possible writers). `tests/test_hook_library.py` checks that every `hooks/lib` function is fully annotated and that `approval.py` decides the same without `phase_gate.py`.

**Five more hook fixes,** found by the new differential and replay tests: a PowerShell pipeline into a deleter or writer with no path (`Get-ChildItem src | Remove-Item`) is refused as an unplaced write; a question such as `ok?` or `approve?` no longer approves; a pause phrase inside pasted fenced or quoted text no longer stops work; `touch src/sp\ ace.txt` is one target; the backup files of `sed -i.bak`, `sed --in-place=SUF` and `perl -i.bak` are predicted.

**Faster hook tests.** The approval, phase-gate and gate-regression tests decide in-process and keep a few real-process smoke tests each; `WORKFLOW_AXA_TEST_HOOK_PROCESS=1` runs them all as processes again. The full suite runs in about 4 minutes with `tools/run_shards.py`.

**Hooks refuse what they can't place.** In a workflow session, a shell write whose destination the checker can't place is refused (deny by default). The refusal says how to go on: write each destination as an explicit path, use the Edit or Write tool, or list `run: <the exact command>` among the offer's operations to approve an unusual command. Windows path spellings such as `\\?\C:\…` and `\\localhost\C$\…` now count as project paths. A checker crash or timeout now refuses instead of allowing; the legacy approval check stops after 12 seconds, inside the host's 20-second hook limit.

**Owner-only commands are refused in workflow sessions:** `activate_rules.py --apply`, `global_policy.py --apply`, `verification_summary.py --write` and `legacy_inventory.py --apply`. The owner runs them.

**Approvals.** An approval counts only for sessions working on that offer's task; a resumed session names its task once. A typed "yes", "ok", "ja" or "akkoord", or a bold approval, now lifts a "don't implement until I approve" pause. Globs: `**` counts only as a whole path segment; `src/**/a.ts` covers `src/a.ts`; `src/**` does not cover the folder `src` itself, so list `src/` to allow it.

**Read-only routes.** plan-review, interrogate and spar refuse project writes, and so does the Inspect route. wait-what refuses every write until the owner's next message.

**Records.** `record.py offer create` refuses until the task's PLAN.md records the agreement (agreed, waived, legacy or not required). `completion_check.py` warns, without blocking, when the task's diff may weaken a test (a removed or rewritten assertion, an added skip or xfail, a looser tolerance, a deleted test file). One lock module, `skills/workflow/scripts/task_lock.py`, guards parallel record writes.

**Hook state and logs.** Hook caches are signed with a per-user key in `~/.workflow-axa/hook-key`; a cache without a valid signature is discarded. Refusals and internal errors go to `~/.workflow-axa/hook.log` (one JSON object per line, rotated at 1 MB; `WORKFLOW_AXA_HOOK_LOG` sets another path). Session start summarizes recent hook errors.

**Workflow speed.** One full baseline per task. Each ticket runs only the checks its files affect plus earlier failures. Slow suites (e2e, browser, device) run once at delivery unless a ticket touches what they cover. TASK-REPORT.md and FLOWCHART-DESIGN.md are required reads only when a report is rendered. verify-app is split into SKILL.md and SECTIONS.md.

**Rules.** CORE.md is the one owner of "Never install anything" and its two exceptions: the owner's explicit OK in their latest words, or linking an existing install into a worktree. Rules version 1.9.1 (rules CHANGES.md).

**Tooling (source checkout only).**
- CI (`.github/workflows/ci.yml`): Windows and Ubuntu with Python 3.10 and 3.14, tests in four shards, ruff blocking, mypy on `hooks/` not blocking yet, and a job that checks VALIDATION.md names an ancestor of HEAD.
- `pyproject.toml` holds ruff, mypy and mutmut settings only. mutmut edits files in place: run it only in a throwaway checkout.
- `tools/quick_check.py` runs the validator and the test modules related to the changed files, in parallel. It leaves out tests recorded at 60 seconds or more and lists them as NOT RUN; `--all-tests` runs them.
- `tools/run_shards.py` runs the full suite in parallel (about 4 minutes, against over an hour serially). `--record` refreshes `tests/timings.json`.
- `tools/git-hooks/pre-commit` runs `quick_check.py --staged`. It is not enabled; see AGENTS.md.
- `verification_summary.py`: `--write` refuses a tree with uncommitted changes unless `--allow-dirty` (the record says so); `--check-ancestry` is new; the test summary separates behaviour tests from text-contract tests.
- `validate.py` adds static checks: code references by name, owner key phrases from CONTEXT.md, owner files outside docs/plans and docs/archive, stale paths, archived skills still referenced, and import boundaries between hooks/, skills/ and tools/ (allowed cross-loads are listed in `CROSS_LOADS`).
- `tools/run_evals.py` (dry run by default; `--live` needs `--total-budget-usd`) and `tools/grade_trace.py` grade live-host traces against a case's `trace_checks`.

**One evidence rule for live results.** `tools/grade_trace.py` `result_problems()` is the one definition. A result other than NOT_RUN needs the candidate it ran on and evidence that names `docs/plans/<task>` and cites O or V lines found in that task's FINDINGS.md. `tests/live_results.py`, the case schema, the spar scenarios and the evidence files all use it. Before, a case in `cases.json` passed with any non-empty evidence.

**Tests.** New modules: `test_bypass_corpus`, `test_hook_runtime` (timing checks are ratios), `test_static_checks`, `test_offer_transitions`, `test_offer_model` (with `tests/model/`; `docs/formal/OfferScope.tla` is not run with TLC, which is not installed), `test_rule_enforcement`, `test_eval_harness` (with `tests/fixtures/eval-traces/`), `test_quick_check`, `test_shell_differential` (needs Git Bash or PowerShell), `test_transcript_replay` (with `tests/fixtures/transcripts/`; a `known_bug` field marks a case that shows a known bug), `test_parser_properties` and `test_hook_inprocess` (with `tests/hook_harness.py`). Word budgets live in `tests/budgets.json` and `tests/budgets.py`. `baseline_state.py` reads tool versions from `WORKFLOW_AXA_TOOL_VERSIONS` when set. Live cases use schema 2 with `trace_checks` and `rubric`; cases B33 to B45 are new.

**Not checked:** a live session with these hooks; TLC on the formal model; mutation testing.

## 2.15.0 — documented ticket states, review snapshot notes, offer extend, clearer worktree refusals (2026-12-05)

Task records: docs/plans/2026-12-05-retro-bare-skin-session. From a retro of a bare-skin session.

**Documented ticket states.** A ticket whose Status is `Implemented — verification pending` (any dash or capital) now ticks with `record.py tick` and `open_items.py` lists it as IMPLEMENTED, VERIFICATION PENDING. The word "pending" in the state's own name was read as unfinished verification; a pending human check or other words after the name still refuse.

**Review snapshot notes.** `record.py append` and `new` print a note (never a refusal) when a FINDINGS.md review line names an S-ID with no snapshot, or is not in the form `completion_check.py` reads. workflow-execute step 6 says so.

**Offer extend.** `record.py offer extend <task> <id> <additions.json>` adds paths, operations, checks or one sentence of behaviour to the current offer; added paths become delegable when the offer delegated all its files. `offer revise` keeps the earlier delegable paths and operations when its input leaves them out, and says so. New offers use presentation format 5: a revision opens with "Changed since offer #N", and "Delegable files" reads "All allowed files." when they equal the allowed files. Offers in formats 1 to 4 render as before. A revision is still approved only through its own presented question and the owner's answer.

**Worktree refusals.** In a repository with several worktrees, a brace without a comma such as `{lang}` is no longer read as a wildcard; brace lists, nested or quoted, still are. Sed and grep text gets no exemption (owner's decision). Both worktree refusals list the other worktrees with their branch, which are merged into the main branch and which folders are missing, and name any top-level linked folder (a `node_modules` junction) with the advice to remove it as a link first: removing a worktree deleted a main checkout's packages through such a junction.

**Tests.** `test_retro_bare_skin_fixes.py` (30 cases from the session's real text, including a real junction fixture whose target stays untouched).

**Not checked:** a live session with the new hook before this release. Until an installation has this version, a format 5 offer made with the new scripts is approved only in the text the installed hook prints.

## 2.14.0 — a UI plan names its kit parts before approval; Frigate retro fixes (2026-12-05)

Task records: docs/plans/2026-12-05-retro-ui-kit-gate and docs/plans/2026-11-28-retro-frigate-session.

**Screen change in every plan report.** A plan report waiting for approval (or approved) now has to say whether users see a change on screen, also when it has no `task_report`: top-level `screen_change`, `visible` or `none`. `visible` needs the application screen diagram (`ui_review`), and in `reuse` mode each proposed screen there already has to name the kit or existing element it copies. Before, only reports with a `task_report` were checked, and the starting template `codebase-map/examples/review.json` had none, so a UI plan could be approved with no kit part named. In a command-center session the agent then picked a table block after approval and the owner rejected it mid-build. With a `task_report`, `screen_change` stays there, and a second copy at the top level is refused. With a design kit, an element's `locator` names the kit item and variant (UI-FLOW.md), and `workflow-specify` asks the offer's behaviour summary to name them too.

**Frigate retro fixes** (commit 2ee64a6, not released before): `completion_check.py rebaseline` renews a worktree task's baseline, and each path it would stop counting must be named with `--drop`; `record.py tick` quotes the word that blocked a ticket and no longer reads "0 failed" as incomplete; `record.py append` assigns the next free V/S number; `workflow-specify` asks each ticket to update the documents for what it builds and the question's text to be the `--question` output unchanged.

**Tests.** `test_task_report.py`: an approval-ready review without `task_report` must declare `screen_change`; `visible` needs the screen diagram; a duplicate is refused. `test_retro_frigate_fixes.py` for the Frigate fixes.

**Not checked:** a live session. The command-center report that started this was made by a stale local copy of `codebase-map` (schema 1) under `~/.claude/skills`, which this release does not reach; session start already names such copies.

## 2.13.0 — agent messages are not the owner's; fewer false refusals (2026-11-27)

Task records: docs/plans/2026-11-27-retro-fixes. From a retro of two long sessions (Hooqd and the Xerocast launcher).

**Agent messages.** T3 Code delivers a message from another agent as a plain user message that starts with `[T3 Code: the agent in T3 thread "…" sent this message, not the user.]`. The approval hook now ignores such a message: it cannot approve, narrow, withdraw, pause or resume an offer. Before, a coordinator agent's "only" or "but" suspended an approved offer. Narrowing words inside fenced code or `>` quote lines no longer count either, so pasted output does not narrow an approval. A withdrawal is still read from the whole message, and the owner's own words are read as before.

**Fewer false refusals.** In a repository with several worktrees, the hook refused commands it could not place. These now pass:
- `sh -n <script>`, PowerShell `2>$null`, the command text after `adb shell`;
- the message of `git commit -m`;
- a quoted heredoc that one `record.py` call or `git commit -F -` reads as data.

A heredoc that a shell or interpreter reads is still judged by its body. Other fixes:
- An offer path `folder/` also covers the folder itself.
- `--name:` counts as a CSS custom property only in files that can carry CSS, so a PHP console signature such as `{--force : …}` is not styling.
- An approved offer can list `run: <exact command>` for a project's own test runner. Only that exact text passes the placement check.

**Baseline and machine files.** `workflow-execute` names the completion baseline (`completion_check.py baseline`) under "Before you start" for every route, and `open_items.py --task` warns when implementation started without `completion.json`. Session start reports a missing `~/.workflow-axa/settings.json` or `ARTIFACTS.md` when the global CLAUDE.md names that folder.

**Tests.** Nine new tests in `test_approval_hook.py`, `test_offers.py`, `test_open_items.py` and `test_duplicate_skills_hook.py`; each failed on 2.12.0.

**Checked:** full suite and validate (VALIDATION.md); an independent review on both axes plus blast radius in four rounds, eight hook findings and one spec finding repaired, the last round passed.

**Not checked:** a live T3 session with an agent-sent message; a live PowerShell or adb session. Unfenced pastes still narrow an offer, and `adb shell "echo $(rm $p)"` passes as it did before.

## 2.12.0 — reviews read the output first; cited sources are opened (2026-11-24)

Task records: docs/plans/2026-11-24-reviewer-output-and-sources.

**Output read.** When the reviewed work makes a message, report, dashboard or document for a person, a fresh reviewer first gets only the finished output and who reads it.
- The reviewer says which question each part answers and names the obvious questions left out. The plan and code reviews start after that.
- The owner gets the left-out questions in one question before delivery, unless the agreement or the approved offer excludes them in words. They are never notes, and delivery waits for the answer.
- It costs one extra reviewer per finished output, and one more when the content changes. Agent instructions and rewordings that keep the content are left out. A plan or an idea is read through its current output or a sample, else it is NOT VERIFIED. Without subagents it is a labeled self-check.
- The rule stands in `skills/workflow/AUDIT.md`. `code-review`, `plan-review`, `/spar` and `workflow-deliver` point to it. In `/spar` the reader is no debater launch.

**Cited sources.** An outside source named for a method, formula, number, threshold or standard carries its URL (offline: file and page) and the exact sentence or formula that was read. Otherwise the text says "unverified" and why.
- This holds for question cards and offers, before they are sent. Reviewers open each source, and a breach is a finding. A source that a reviewer cannot open stays unverified.
- The rule stands in `skills/workflow/WRITING.md`. Unslop 5 now points to it, because it asked only for a source's name. `grilling`, `workflow-specify`, `code-review`, `plan-review` and `/spar` point to it too.

**Tests.** `test_reader_and_sources.py` (14 tests), live cases B31 and B32 (not run), and the size limit of `/spar` from 1700 to 1740 words.

**Checked:** full suite and validate (VALIDATION.md); an independent review on both axes plus blast radius, four findings repaired; four test runs on made-up material. A code review with the old text did not name a missing comparison with an earlier period, and an output reader with the new text did. That is one run each, in different roles. Both the old and the new plan review caught a wrong cited section.

**Not checked:** a live session that follows the rules on its own; an agent writing a question card with a source; `/spar` with the output read; Codex. The two runs with the new text came before the four repairs and were not repeated. The text that tells the reader what to return did not change after them.

## 2.11.1 — approvals survive delegated results; refusals give the real reason (2026-11-24)

Task records: docs/plans/2026-11-24-approval-hook-fixes. The spar behind it: docs/spar/2026-11-24-approval-hook-fixes/SPAR.md. Found in a long workflow-paperclip session where the owner approved the same unchanged offer six times.

**Host messages no longer cancel an approval.**
- T3 Code hands a delegated result back as `Delegated task node:… (title) in child thread … [completed]:`. The hook only knew the shape without "in child thread", so each GPT result counted as an owner message, and a "but", "only" or "never" in it suspended the approved offer.
- T3's context handoffs and "the T3 server restarted" notes were read as owner messages too. Now only a `User message:` inside them counts, so an owner's "stop" delivered that way still stops.
- Task notifications and question answers already never counted; tests now pin that.

**A refusal names the offer that matters.** It leads with the newest live offer and why it isn't approved, then approved offers for other files. Superseded and revoked offers are left out; before, superseded #1-#3 filled the list and hid the reason for the live one.

**Read-only offer commands pass.** `record.py offer … --help`, `present`, `show` and `list` were refused as writes to files named "revise" or "present" when record.py sat in a shell variable (`$R`). The hook now reads offer commands from its own command parse. `offer derive` keeps its parent check, through a variable too, and is refused when the hook can't read the task folder or the parent offer.

**Builder briefs.** A builder quotes the test runner's verbatim summary line for every test count and gives a file:line for every claim about existing behaviour (`workflow-execute` "Briefs").

**Tests.** 7 new tests with the real message shapes and commands; two tests moved to the new refusal wording; the record.py test in test_offers no longer depends on the machine's CSS setting.

**Checked:** full suite and validate (VALIDATION.md); a read-only replay of the paperclip transcript: the offer stays approved through the four results that suspended it; independent reviews (both axes plus blast radius).

**Not checked:** a live session with new delegated results on the installed release; Codex.

**Known:** when record.py's variable was set in an earlier shell call, the hook can't see it, so no derive check runs (as before).

## 2.11.0 — /spar argues about ideas, every label explained (2026-11-20)

Task records: docs/plans/2026-11-20-spar-rework and 2026-11-20-release-2-11-0. The spar behind it: docs/spar/2026-11-19-architecture-review/SPAR.md.

**/spar agrees on ideas, not on wording.**
- Each debater answers every decision point with agree, disagree or mis-framed, in one line of its own words. The conclusion quotes both lines.
- "Both debaters agree" is written only when both said agree to the same point and neither added a condition the other lacks. Otherwise the conclusion shows the two quotes without a label.
- Exact-text acceptance, "an accept with amendments is a reject", "any later edit voids the acceptance", the separate synthesis brief and the S-ids are gone. A bounded spar ends when you can choose, and lasting dissent is a valid ending. Until agreement stays as an opt-in.
- The conclusion never claims your agreement before you give your verdict.

**Fewer stops.**
- One start card asks for the effort, the debaters, the record and 3 to 6 proposed success criteria, which "yes" accepts.
- The frame line is a receipt that needs no reply.
- Every owner choice that can be asked at the pause after the openings is asked in that same message, not one after another.
- Your verdict and the next move share the closing card.
- Launch limits are Quick 4, Normal 8 and Thorough 12. The old 6, 10 and 14 included the removed synthesis check.

**Evidence first.**
- An explicit evidence step runs before the openings, and the coordinator checks the decisive claim.
- Your factual claims reach the debaters from the first exchange on, marked "not yet checked". The debaters check them or say they could not.
- When only one model can debate, the start card says that helpers of the same model tend to agree at once.
- Every brief says "This brief is your whole task: read only, load no skills, ask no one."

**Every label shows its meaning.** `skills/workflow/WRITING.md` "Chat replies" rule 7: in every owner-facing message, commit and pull-request text and HTML reports included, a label (such as S4, (b) or test_r44) comes after its plain meaning. A label seen only earlier, or in a part that failed to send, counts as unseen. No question opens until every part of a long message has arrived. grilling and SPAR-FILE.md point to the rule.

**Tests.**
- Wording pins of the removed rules became behaviour checks.
- Five new live cases are in `tests/behavioral/spar.json`.

**Checked:**
- Full suite: 1706 tests OK. validate: PASS.
- Four independent review rounds.
- A live before-and-after replay (Claude CLI, single model) of the same cases on 2.10.0's predecessor and on the candidate:
  - stops before the first exchange went from 3 to 2;
  - an unchecked owner claim was checked instead of adopted;
  - no fake agreement and no safeguard regression.

**Not checked:**
- A cross-model spar in T3 Code on the installed release.
- Codex.
- The failed-send and last-exchange cases.
- One run per case.

**Known:**
- The spar skill stayed near its old size (about 3,480 words), because kept rules are pinned word for word by tests.
- On a hidden-decision request, grilling stated "the choice resets on restart" as an assumption instead of asking it. The follow-up was left for later by the owner.

## 2.10.0 — faster workflow: cheaper hooks, less reading, fewer stops (2026-11-19)

Task record: docs/plans/2026-11-19-workflow-speed.

**Fewer stops for the owner.**
- One-ticket work with no open choice gets no separate agreement question. The offer carries the agreement, and the checkpoint records `not required — one-ticket offer`.
- Grilling asks every open question in one round, each with a recommendation. A second round holds only questions whose options depend on the first answers.
- A lightweight offer is one short message: what changes, its files and its check. Its question has two answers, *Approve* and *Change something*, and no report option.
- After an offer shown as text, a typed answer label counts like a click. "Approve from this summary" approves, "Show review.html first" asks for the report first, and "Change something" approves nothing. Punctuation and bold or italic markers around the label are ignored.
- A one-ticket diff or lightweight edit of about 300 changed lines or fewer, with no blast-radius trigger, gets one reviewer who writes both reports. Larger or riskier diffs keep two reviewers.
- A review finding counts only with a command that reproduces it, or a `file:line` with the failure it causes. Everything else is a note and starts no repair round.
- A refused `git commit`, `git push` or MCP tool names the offer that lists it and the real reason it is not approved: shown only through a message tool, presented text that differs from `record.py offer present` (with the first differing line), or `/approve N` with more text after it. The refusal says how to present the offer: the question tool with the `--question` output, or the exact text at the end of the reply. The promise of a "one step" approval is gone; that route never existed. `/approve N` still counts only as a whole message.
- Step 5 of `workflow-specify` and VISUAL-REVIEW.md name the question tool as the default presentation wherever the host has one. A host message tool such as `send_to_user` is not a presentation.

**Less reading for the agent.** Rare cases moved out of the always-read files into new files. Each is read only when its case comes up:

| New file | Read when |
|---|---|
| `skills/workflow/LEGACY-APPROVALS.md` | A checkpoint has an `Approval (gate two)` line or a `legacy` Agreement |
| `skills/workflow/PAID-EVALUATION.md` | Before a separately paid model or evaluation batch |
| `skills/workflow/WRITING-FOR-REVIEW.md` | Before a report's JSON is written or rendered, and before a plan or final report is presented |
| `skills/workflow/WRITING-EXAMPLE.md` | When documentation is rewritten and a worked example helps |
| `skills/workflow/REPORT-FILES.md` | When qualified ticket IDs go into a report, or after a replacement report is accepted |
| `skills/workflow/HOST-GOALS.md` | Before a host goal is used, or when `/goal` feedback restarts an approval wait |
| `skills/workflow/TASK-HISTORY.md` | When a plan changes after agreement, an older task is resumed or tidied, or UI state or an ADR is recorded |
| `skills/workflow/RECIPE-CHANGES.md` | On resume, or when evidence changes the recipe pick |
| `skills/workflow/WORKTREE-DEPENDENCIES.md` | When a fresh worktree has no installed dependencies |
| `skills/workflow/AUDIT-REPORTS.md` | When a change touches report or visualizer code |
| `skills/rule-maker/DOCS-SHAPE.md` | When a project's AGENTS.md, CLAUDE.md or document index is audited or written |
| `skills/rule-maker/READINESS-CASES.md` | When READINESS.md names a less common case |

`workflow-execute` copies the recipe's steps and the tickets into the todo list, opens every worker brief with "the bar in this brief is the whole bar", and starts each ticket of multi-ticket work in a fresh worker. Recipe steps are short imperative lines. Each repeated rule has one owner file in CONTEXT.md. `tools/measure_speed.py` counts the words a path reads (on this candidate: router 8,127, bug fix 19,973 of which 17,779 come before code, lightweight edit 17,660; on 2.9.2: 14,536, 28,726 and 26,163).

**Cheaper hooks.**
- `approval.py` allows a shell call that provably writes nothing (`ls`, `cat`, `grep`, `rg`, `git status`, `git log`, `git diff` and similar) before it loads the gate. No redirect, pipe, `find -exec` or record script qualifies.
- Other calls that write nothing skip the transcript. Calls that need the conversation parse only the lines added since the last call: the parsed lines are cached under the hook cache, and the offer files are checked again at every call.
- `phase_gate.py` (after each call) exits before its heavy imports when the event can produce no output. Read stays in its matcher, because a Read of a report records the fingerprint that legacy tasks need.

Measured with `tools/measure_speed.py`, median of five warm runs, 2.9.2 against round 2 of this task (FINDINGS V2, V4):

| Hook call | Transcript of 1k / 5k / 20k events, 2.9.2 | Same, candidate |
|---|---|---|
| Read-only Bash | 354 / 371 / 537 ms | 210 / 199 / 196 ms |
| Read | 169 / 159 / 180 ms | 112 / 111 / 112 ms |
| Edit | 386 / 482 / 613 ms | 384 / 407 / 468 ms |

**What did not change.** Every change still gets an offer and the one question. The hook still refuses a project write outside an approved offer, and a hook error still refuses writes. Offers created before this version keep their hash: the new `lightweight` field is stored only when true. Tasks in the legacy inventory keep their Approval-line check.

**Checked:** after each round, the full suite and validate (FINDINGS V1, V3). New tests: `test_hook_speed.py` (the same decision for every kind of call, through the hook process), `test_measure_speed.py`, and new classes in `test_approval_hook.py`, `test_gate_notes.py`, `test_flows.py` and `test_offers.py` (tests/README.md "Workflow speed").

**Known limits:**
- A bug fix still reads about 17,800 words before code, above the task's goal of 10,000.
- The measured owner stops for a one-ticket bug stay three (rules readiness, the offer, acceptance at delivery). The baseline pilot's three extra stops came from answer forms the hook now accepts. No pilot has run on this candidate yet.
- The fast path reads command words, not a shell's full grammar. A command it cannot place takes the full check.
- The flaky `test_parallel_appends_lose_nothing` (record.py's lock clean-up under parallel writers) is still an open bug.

## 2.9.2 — the approval hook sees every good offer and says why it refuses (2026-11-19)

**One hand-edited offer no longer hides its whole task.** When an offer file's fields no longer match its hash, only that offer stops counting; the other offers of its task still approve writes, and the refusal names the broken file so the owner can put it back. Before, the approval hook skipped every offer of that task without a word. `offer create` still refuses while a broken file is there, so offer numbers stay safe.

**Refusals point at the right task.** When no approved offer covers a write, the refusal lists the offers of the task the session is on first, then other tasks newest first. Before, it listed the three oldest offers in the whole project.

**Two clearer reasons.** An approve click on a question that didn't contain the offer, and a question whose text differs from the printed offer, now say so and how to ask instead. What counts as an approval is unchanged.

**Checked:** seven new hook tests (each failed before the fix), the full suite and validate, and an independent review that ended with a pass.

**Known limits:**
- An offer that a broken offer file beside it used to hide now counts fully. If its task has an open rules question, that question can now pause a write that another task's offer used to allow.
- The tests use made-up session transcripts; the fix has not yet been seen on a live session with a broken offer file.
- The flaky `test_parallel_appends_lose_nothing` (record.py's lock clean-up under parallel writers) is still an open bug.

## 2.9.1 — check things in the running app: verify-app and reproduce-bug (2026-11-19)

**Two new skills, in two layers.** `verify-app` writes an app's own verify skill in `.claude/skills/verify-<app>/`: how to start the app, drive its screens the way a user does, and capture video, screenshots and one read-only state check, plus a feature map with one section per screen. It also adds screens to the map later and checks the map against the app; `skills/verify-app/GUIDE.md` explains how to add a screen and how to add a new job. `reproduce-bug` is the first job on top: it reproduces a bug report twice in the running app, or checks that a fix commit removes it, and answers Reproduced, Could not reproduce, Blocked, Fix confirmed or Fix not confirmed. Older commits run in a separate worktree, so your working copy is never touched. There is no fix step and nothing runs without a person.

**The guard keeps a run away from production.** A run refuses a production or unset backend before anything starts. The browser resolves only this machine and the allowed backend, uses no proxy, and every request outside the dev server and that backend is blocked and logged, in every browser context and for requests a journey sends itself. Doctor checks the app's dev-server and backend settings and environment before Launch. The machine's own values (backend name, pin) live in an ignored local file, never in the skill. Journeys run through `run.mjs`, which accepts only a short list of options; the explore session is driven one action at a time through `drive.mjs`, which accepts only screen actions and read-only looks and cuts query strings from the addresses it shows.

**The test account is a throwaway one.** Set-up stops until you confirm the test account is a restricted alias used for nothing else; its login is not hidden from the run's output.

Both skills began as copies of another MIT project and are this package's own text now (credits: VENDORED-SKILLS.md).

**Checked:** the full suite (1625 ran, 14 skipped; one failure, the known flaky record.py lock test, which this release does not touch), validate, a strict type check of the guard against Playwright 1.65.1, and an independent review that ended with a pass (S57). Earlier, before the redesign, a live run on one app confirmed a known fix twice before and after, three more fixed bugs came out right, a screen was added by following only the guide, and the guard refused production and blocked other hosts.

**Known limits:**
- The guard's newer parts (the browser-wide and request guards, the device settings, `run.mjs`) have not run in a real browser yet; the first set-up in an app is their first live run.
- Explore needs Playwright 1.65 or newer in the app.
- A redirect that escapes inside a `beforeAll` or `afterAll` hook is logged but does not fail the run.
- Cutting query strings from shown addresses is best effort for common address forms.
- The flaky `test_parallel_appends_lose_nothing` (record.py's lock clean-up under parallel writers) is an open bug.

Task record: docs/plans/2026-11-18-bug-reproducer.

## 2.9.0-rc.4 — /spar brings you in (2026-11-18)

**You decide and judge during a spar.** /spar now has written rules: you decide and judge, the two models argue, and the coordinator only moderates and checks evidence. No new round starts while it depends on a choice only you can make.

- **Grilling first.** Before the models start, /spar asks only what is still unclear about your goal, what success looks like, what's off-limits and which trade-offs you accept. If your request already covers it, it asks nothing.
- **Stops for you.** After the opening positions it always stops: you read both positions and the disagreement that matters most, then give your view or say "no feedback". It also stops every time a choice only you can make comes up, with no fixed number of stops, and for your final say. Before each stop you see what it is about, and every question makes sense without codes.
- **Your input.** Your decisions bind both models. Your opinions and claims go to both, who may push back with reasons; a wrong fact is corrected with evidence.
- **"Agreed" needs you.** It means both models and you accept the exact same text, shown to you in full first. Asking for your final say costs no launches. You can also overrule both models; their objection is recorded.

**Checked:** the full suite and validate; an independent review in four rounds; one live /spar run with two fresh Claudes, in which the grilling, the stop after the openings, your input reaching both models and your choices being asked as they came up all worked.

**Not yet tried live, or known limits:**
- Your final say on a version both models accepted: in the live run one model rejected the last version, so it did not come up.
- The new rules have not yet run Claude against GPT in T3 Code.
- An offer whose text puts a command in backticks shows that part garbled; write such text without backticks for now.
- The rc.3 limits still apply (worktree removal, operation names, delegated review briefs, "S3:"-style openings).

Task records: docs/plans/2026-11-17-spar-owner-in-loop and 2026-11-18-release-rc4.

## 2.9.0-rc.3 — /spar, plain owner questions, one writing rule set, blast radius (2026-11-17)

**Questions you answer read plainly.** Every question to the owner starts with what is being decided and what each answer does. A code such as D31 or T6 appears only after that, as a reference, and the question still makes sense without it. Decisions come as numbered questions with lettered options and a recommendation with its trade-off; a plain fact question stays plain. New offers open with "What you are asked to approve", keep the offer number in the footer, and show only an address or link word as code instead of the whole text. An offer whose text starts with a record code ("Offer #2", "Agreement 7", "T1:") is refused until it leads with its meaning.

**One writing rule set.** `skills/workflow/WRITING.md` now holds every common writing rule: who reads, plain words, document and chat rules, the self-check and the Unslop tells. Its Unslop check runs on every new or changed text a person reads: tickets, plans, findings, decisions, offers, reports, SPAR.md, docs and chat. History, quoted owner answers and approved offers stay word for word. `SIMPLE-ENGLISH.md` keeps only its Strict and CHECK modes, credit and licence. Fixed word swaps (such as "make sure that" for "verify") and the contraction ban are now suggestions; keeping the meaning comes first. The report checker shows them as notes and no longer holds a report back for them. The 25 places that write for a person point to WRITING.md (CONTEXT.md "Places that write for a person"). A request to rewrite or simplify a text now uses these rules and creates no task files.

**/spar, a new skill you start yourself.** A fresh Claude and GPT spar about an idea or a decision until you can choose a next move. One start card asks only what your command left out: how long (quick, normal, thorough, or until agreement with a launch cap you choose), which two models, and whether to keep a SPAR.md in `docs/spar/`. "Agreed" means both models accepted the exact same text. At the end you choose: turn it into a workflow plan, investigate first, continue, or leave it.

**Blast radius and the Unslop check (adapted from pstack by Lauren Tan, MIT).** `skills/code-review/BLAST-RADIUS.md` finds what a change can break outside itself, proves each safety fact on a 1 to 5 evidence ladder or marks it unproven, and ends with the cheapest check before merging. Planning records the safety assumptions, and every recipe names the method at its own step. A change counts as lightweight only after it names what outside the change depends on it; replacing a function other code uses is never lightweight.

**Approval fixes.**
- An approval in one checkout no longer allows changes in another checkout of the same repository.
- Clicking an approval button lifts a "wait for my approval" pause.
- A button answer counts when the host drops the question's final line break; an answer that could belong to two questions counts for nothing.
- The workflow starts on any request to change, move or delete code or files, small ones included.

**Checked:** the full suite and validate; reviews by GPT and a fresh Claude for each part; live runs of /spar (runs 4 and 5) and five live checks of the plain-question and writing behaviour.

**Not yet tried live, or known limits:**
- /spar: turning a kept SPAR.md into a plan, cancelling halfway, one-model mode, and a cross-model run in T3 Code since the start card changed.
- The worktree guard refuses removing a named worktree even with an approved offer, and an offer's operation names must match the hook's names exactly ("git push", "git worktree").
- A review agent delegated through T3 Code can write its brief into the session, where the hook reads it as a new owner message and pauses an approval.
- An offer that starts with a product name followed by a colon or comma (such as "S3: ...") is refused.

Task records: docs/plans/2026-11-17-spar-skill, 2026-11-17-worktree-guard, 2026-11-17-approval-button-unpause, 2026-11-17-question-answer-whitespace, 2026-11-17-pstack-blast-radius-unslop, 2026-11-17-plain-owner-questions, 2026-11-17-offer-link-words and 2026-11-17-release-rc3.

## 2.9.0-rc.2 — readable offers, a visible recipe and a delegate-report fix (2026-11-16)

Fixes from the first live use of 2.9.0-rc.1 (a long T3 Code session on the workflow-paperclip quotations task):

- **T3 delegate reports are not the owner.** T3 Code hands a finished delegated task's report back as a plain user message. The hook read it as the owner speaking: it took the place of the answer to an open offer, and its words read as a narrowing, so the owner's `/approve 1` was refused. A message that starts with `Delegated task node:delegated-task:<id> (<title>) [<status>]:` (after host notes) is now never owner text.
- **Readable offers (format 2).** `record.py offer present` prints the offer as an ordinary message: what will change, the files, protected actions, exclusions, conditions and checks as bullets, then the one question, the answer forms and a footer naming the offer, its hash, its task and its workspace. Values are escaped so they render as written. The agent copies it as the end of its reply (`--question` for the question tool). The hook accepts it only as the visible end of the agent's text since its last tool call, with no `<`, `$$` or fenced block before it and nothing after it. New offers count only in this format; offers recorded before rc.2 keep their format 1 block.
- **Which task the session is on** now follows only real, visible presentations: an offer moves the session only when it is a recorded offer of that task shown exactly as approval needs, and a text presentation only once the owner answers it. A made-up, hidden or later-undone offer no longer redirects a later stop or withdrawal.
- **An offer shown and then another asked by question:** a typed answer no longer counts for the first.
- **The report choice is visible.** The answer line reads "Reply **approve** …, **show report** to see review.html first, or tell me what to change"; typed "show report" counts like `/report <N>`; a button may end in "(Recommended)". workflow-specify step 5 uses the question tool whenever the host offers one and writes "**I recommend the report first**, because …" when the change touches saved data, auth, a public interface, a migration, deletion, money, more than one owner or visible UI. An offer's presentation ends the reply: no state line after it.
- **The recipe pick is visible.** The router shows `Recipe: <name> (<plain meaning>) — <reason>. Say so if you meant something else.` at task entry, revision entry and resume; workflow-clarify and resume point to it, so a new request in a long session gets it too. The classification question may come once per task and once more for a revision that changes the kind of work; the checkpoint records the pick and the question. New `routing_cases` in tests/behavioral/flows.json (live-host, NOT_RUN).

Reviewed by GPT-6 Astra and Claude Opus in rounds until both agreed. Task records: docs/plans/2026-11-15-workflow-redesign (FINDINGS V17).

## 2.9.0-rc.1 — the offer model and a smaller package (2026-11-16)

The offer model:

- Every change ends with an **offer** and **one question**: *Show review.html first*, *Approve from this summary* or *Change something*. A lightweight edit gets the minimal offer (its files, its check and a one-line why); one-ticket work gets the one-ticket offer; multi-ticket work gets the full ticket list. The small change route is folded into the one-ticket offer.
- The plan report is built only when the owner answers *Show review.html first* or asks for it.
- The owner's answer approves the offer; the hook reads it from the conversation and checks it again in later sessions. A later withdrawal or narrowing ends the approval; a stop only pauses it. Git writes and MCP write tools need their operation named in the offer. Offer records (`docs/plans/<task>/offers/`) are written only through `record.py offer`.
- Record writes no longer switch the task the hook binds an answer to. The owner naming a task and an offer presentation still do.

Hooks:

- New `hooks/approval.py` is the PreToolUse checker and takes over the approval role of `phase_gate.py`. `phase_gate.py` stays as the legacy checker and shared library: it still checks tasks approved before the offer model, and it keeps the PostToolUse and UserPromptSubmit hooks.
- New `skills/workflow/scripts/legacy_inventory.py`: the owner lists, once at the upgrade, the tasks that keep their `Approval:` line. A task not on that frozen list uses offers only.
- Removed: `plain_reply.py`, `phase_reads.py` and `truncated_read.py`. Their kept checks are mapped in docs/RULE-CONTRACTS.md "Removed with their hooks". There is no Stop hook. The required-read check now uses the library `hooks/read_evidence.py`, and fails closed when it can't load.
- `duplicate_skills.py` only diagnoses: it names second copies at session start and explains how to settle them; it never blocks.

Delivery, recipes and fallbacks:

- New `skills/workflow-deliver/scripts/completion_check.py` (baseline, snapshot, check): Done needs every changed path covered by a review of its exact bytes. It replaces the Stop hook's "Done without review" check.
- New `skills/workflow/flows/` recipes (bug, feature, new-project, ui, refactor, architecture, performance, migration, docs-tests). The router picks one from `flows/INDEX.md`.
- New `skills/workflow/FALLBACKS.md`: the named fallback for each missing tool or check, and the short list of conditions that may pause work.

The CSS switch:

- Each machine has one CSS switch in `~/.workflow-axa/settings.json`, off by default; `skills/workflow/scripts/settings.py` shows and changes it. While it is off, `approval.py` refuses styling writes. Changing the switch needs the owner's Yes to that exact question. A project DESIGN.md with `css: never` keeps it off there.
- The global artifact policy is revision 2.9.0: its block now names the settings file, and `global_policy.py --apply` creates `settings.json` with CSS off only when it is missing.

Skills (19 skills):

- `resume` replaces `task-status` and `resume-task` (status, continue and handoff modes). `rule-maker` diagnose mode replaces `workflow-doctor`.
- `implement-spec` and `retro` are archived in `docs/archive/skills/`; `tools/digest_sessions.py` stays in the source checkout. `simple-english` is now the reference text `skills/workflow/SIMPLE-ENGLISH.md`.
- New user-invoked skills: `interrogate` (with `scripts/snapshot.py`), `no-comments` and `wait-what`.
- `code-review` checks comments and reader load, and adds a blast-radius step when shared code changes.

Rules library 1.9.0 (rules CHANGES.md): DESIGN.md is the one owner of the styling rules and has the CSS switch; CORE.md comment rules; the readiness question *Set up rules now* or *Skip for this task*; the standing diagnostic allowance; protections and preferences. **Project action:** a project that requires doc comments says so in its rules; a project that must never get new CSS adds `css: never`.

Docs: README, UPGRADE (the inventory, the renamed skills, "Back to rc.39"), docs/ARCHITECTURE.md, docs/RULE-CONTRACTS.md, CONTEXT.md, docs/EVALUATION.md, docs/DESIGN.md and tests/README.md describe the offer model.

Version fields: `.claude-plugin/plugin.json`, the rules `version.json` package version, `RENDERER_VERSION` in `skills/codebase-map/scripts/render_report.py` and the `candidate_version` of the four live-case files under `tests/behavioral/` are 2.9.0-rc.1. Rules library 1.9.0. Global artifact policy 2.9.0.

Limits:

- The observed `/interrogate` run on a seeded bug and the `/no-comments` dry run are unmet, pending the owner's run budget.
- The T26 pilot (fresh host runs compared with the rc.39 sample) is pending.
- Live host checks are limited to the T16 ledger. The T16 host copy under `.artifacts/` was built from rc.39 plus the candidate texts, so it is not evidence for 2.9.0-rc.1 itself.
- VALIDATION.md is bound to an uncommitted working tree.
- A known intermittent failure: `test_record_safety.test_parallel_appends_lose_nothing` sometimes leaves `FINDINGS.md.lock` (about 1 run in 30). It also happens on rc.39.

## 2.8.0-rc.39 — bold approvals and one-run validation (2026-11-12)

- Approval quotes: a typed answer in bold or italics (`**Approve r1, no report**`, `_..._`, `***...***`) now matches its quote. Only the comparison of a quote with the owner's message ignores these markers; refusals, installs, commits and pauses read the owner's words as before. Markers inside a word (`my__task`) stay.
- `tools/verification_summary.py --run --write` refreshes VALIDATION.md's current section (new versions, no copied results) before it runs the checks, so one run brings VALIDATION.md to a new version. The working-tree fact is read before that first write.
- Found, not changed: in T3 Code (observed 2026-11-12), the visible text of an assistant message that also calls a tool is not stored in the session log, so a plan presented in such a message does not count. Present the plan in a message that ends the turn; docs/RULE-CONTRACTS.md hook candidate 7.

## 2.8.0-rc.38 — approval gate checks (2026-11-12)

Gate (`hooks/phase_gate.py`, Claude Code only, in sessions where the gate is active):

- Checkpoint heading: the gate finds the checkpoint under any heading level whose text starts "Current checkpoint", for example `### Current checkpoint (D4)`. The section ends at the next heading of the same or a higher level. Before this change, only an exact `## Current checkpoint` heading counted, and the gate read the whole PLAN, so an old "approved r7" could outrank the current approval. Limit: a `# ` line inside a fenced code block also ends the section.
- Agreement before code: on the two-gate route (the checkpoint has an `Approval (gate two)` line and the approval is not legacy), a project or Git write is refused until the `Agreement (gate one):` line, or a plain `Agreement:` line, says agreed, waived, legacy or "not required". The first state word decides: "agreed ..., awaiting approval" passes, but a line that starts with a word such as "pending", "proposed", "awaiting" or "not agreed" is refused. Single-gate tasks, lightweight edits and the small change route are not checked. The refusal names the line and says to record the owner's agreement answer.
- Bulk deletes: in an active session the gate refuses `git clean` (except `-n` or `--dry-run`), a delete of `.artifacts` itself and a wildcard delete under `.artifacts`. It reads `git clean` from the parsed command words, also inside `bash -c`, `powershell -Command` and `cmd /c`. The words in a commit message, an echo or a heredoc do not count. Named files and folders stay deletable. Limits: `find -delete`, `shutil.rmtree`, `rm -rf .art*` and combined flags such as `zsh -lc` are not seen, and a `[` in a folder name counts as a wildcard.
- Notes, never refusals: after an Edit, Write or MultiEdit of an application file, the gate adds a note when the edit adds styling. Styling means the style cues of `skills/ui-design/scripts/review_ui_diff.py`, or a stylesheet rule in a `.css`, `.scss`, `.sass`, `.less` or `.styl` file. On the small change route it also notes a new tag or class in a listed file. Markdown, `docs/plans`, `.artifacts` and test files are excluded, and texts over 4,000,000 characters are skipped. Limits: code such as `Array<string>` gives false tag notes, and when `git show` fails every existing style in a Write counts as new.
- Linked worktrees: when the gate refuses a write in a linked worktree for a missing approval and the worktree's copy of the task's PLAN.md differs from the main checkout's copy, the refusal names both copies. The refusal itself is unchanged.

Not changed (owner decision): the report and plan waiver wording (hook candidates 1 and 6).

Found, not fixed (new hook candidates 7 and 8 in `docs/RULE-CONTRACTS.md`):

- An approval chosen in a question in the same assistant message as the presentation, an approval typed in bold, and a one-word approval were refused. The cause is not confirmed.
- Approvals are not shared with linked worktrees. A subagent in a linked worktree cannot see the main session's approval.
- A local directory marketplace can load `hooks/` from a source checkout. There, a hook edit is live at once, and a half-written hooks file breaks the gate in every session. `skills/workflow/SETUP.md` now says to build hook changes in a copy first.

Documents: `docs/RULE-CONTRACTS.md` names the new checks with line references, marks candidates 2 to 5 done and adds candidates 7 and 8. `skills/workflow/SETUP.md`, `docs/ARCHITECTURE.md`, the `hooks/hooks.json` description and `tests/README.md` describe the new checks.

Tests: new `tests/test_gate_notes.py` (`StyleNotes`). New classes in `tests/test_gate_regressions.py`: `CheckpointHeadingRegressions`, `AgreementGateRegressions`, `BulkArtifactDeletes`, `LinkedWorktreeCopies`. Two new pins in `AltinstarRegressions`: "R6 (FSR)" and "D4-R6" are not revisions, and a report named only in an answered approval question counts as presented. The `task` helper in `tests/test_phase_gate_hook.py` adds a default `Agreement (gate one): agreed` line to a two-gate task without one.

Version fields: `.claude-plugin/plugin.json`, the rules `version.json` package version, `RENDERER_VERSION` in `skills/codebase-map/scripts/render_report.py` and the `candidate_version` of the four live-case files under `tests/behavioral/` are 2.8.0-rc.38. Rules library stays 1.8.8.

Limits:

- Observed in a fresh Claude Code session after reinstall: a write refused while a fixture task's Agreement line was pending. The allowed case after "agreed" is covered by tests only.

## 2.8.0-rc.37 — owned skills, rule contracts and docs check (2026-11-12)

Owned skills:

- The skills that began as copies of other MIT projects (`grilling`, `tdd`, `code-review`, `writing-for-agents`, `codebase-design`, `domain-modeling`, `implement-spec`, `retro`, `simple-english`) are now single texts maintained in this package. The banner and the "workflow-axa adaptation" section are gone: each rule of the old adaptation is part of the text, or a task decision records why it was dropped. Each folder keeps its `LICENSE`.
- No file under `skills/` names where a skill came from. The new `tests/test_owned_skills.py` checks this and checks that each of the nine folders keeps its `LICENSE`. `skills/codebase-map/FLOWCHART-DESIGN.md` no longer names the design project that inspired it.
- `VENDORED-SKILLS.md` is now a short credits and license note: mattpocock/skills (MIT, Matt Pocock), AminBlg/SimpleEnglish (MIT) and the diagram-design inspiration for the flowchart style.
- `tools/vendor_specialists.py` and `tests/test_vendored_specialists.py` are removed. `tools/validate.py` checks the whole text of these skills like any other skill: rejected words, repeated paragraphs, word budgets, and a required `LICENSE`.

Specialists:

- `skills/workflow/specialists.json`, `skills/workflow/scripts/check_specialists.py` and `tests/test_specialists.py` are removed. Optional external specialists stay named in `skills/workflow/SPECIALISTS.md` and are checked only when a step needs one. The disk inventory and the baseline comparison of external copies are dropped.

Rule contracts:

- New `docs/RULE-CONTRACTS.md`. For each hard rule (agreement, implementation approval, small change, never write CSS, artifact cleanup) it states when the rule applies, what blocks it, what to do when blocked and what checks it. It labels the main rules of every skill as hard rule, procedure or judgment call, and lists hook candidates. No hook changed.
- `CONTEXT.md` defines "hard rule", "procedure" and "judgment call".

Skill descriptions:

- Skill descriptions are shorter, with the main use first (about 30 percent shorter in total). Claude Code gives the skill list a budget of about 1% of the context window and drops the descriptions of the least-used skills when the list is over it. README.md names the two settings that help: `skillListingBudgetFraction` and `skillOverrides`.

Docs check:

- `skills/rule-maker/scripts/docs_check.py` skips folders that Git ignores at any depth. A folder that nothing links and that has its own `LICENSE` is reported once, as a `third-party-folder` note, instead of once per file. A folder with a `SKILL.md` is not a third-party folder.

Rules library 1.8.8:

- `SOURCES.md`, `TESTING.md` and `RUST.md` no longer name source projects. `skills/rule-maker/rules/CHANGES.md` lists the change.

Version fields: `.claude-plugin/plugin.json`, the rules `version.json` package version, `RENDERER_VERSION` in `skills/codebase-map/scripts/render_report.py` and the `candidate_version` of the four live-case files under `tests/behavioral/` are 2.8.0-rc.37.

Limits:

- `VALIDATION.md` holds the generated run on the committed rc.37 tree. Browser, visual and host checks were not run.
- Not verified yet: a fresh Claude Code session that shows the skill descriptions after reinstall.

## 2.8.0-rc.36 — one language, documentation checks and a small change route (2026-11-11)

Gate and hooks:

- Phase entry: the Stop hook checks a phase only after a real start (a Skill call, a typed workflow command or a record write). A whole read of a phase SKILL.md file no longer enters the phase for those checks. A tool input that contains the folder name "workflow-axa" no longer makes a session a workflow session. The write gate turns on exactly as before.
- Task switch and git file writes: the records of a second task no longer stop edits that the approval of the first task covers. In every unclear case the stop remains. Git commands that write files (`git apply`, `git checkout --`, `git restore`) are checked against the approved write paths. A record write through a shell variable is recognized.
- Small change route: a new route for a visible edit to the text, order or visibility of existing elements on one screen. The edit adds no element, file, data, interface or dependency. The agent offers a `Small change:` line with the files and a description. The user's quoted yes to that exact offer replaces both approvals. The task has no plan report, screen diagram or delivery report. A later session continues only after a new yes on a separate `Reconfirmed (gate two): small change` line. The original Approval quote never changes. The gate refuses deletions, moves and files that the offer does not list. On a task that already has a plan report, the gate ignores the line and says why. An offer line wrapped in inline code counts like a plain one.
- Disposable test projects under `.artifacts` that have their own `.git` folder stay writable, like the rest of `.artifacts`.
- Reply marks: the gate kept only the last 50 marks per report, and every subagent hand-back added one. In a long session the mark of the user's real answer was dropped and an approved task was refused. A mark is now kept only when none exists since the last user message.
- When the superpowers plugin is enabled, the duplicate guard's session-start note names each superpowers skill that overlaps a workflow-axa skill. For each one it names the workflow-axa skill to use instead. It disables nothing.
- `STATE_VERSION` 25 (older caches are rebuilt).

Rule-maker and documents:

- New `skills/rule-maker/scripts/docs_check.py`. It reads the Markdown links in AGENTS.md and in the indexes that AGENTS.md links. It reports broken links, documents that nothing reaches, index cycles, depth and size. It also reports a CLAUDE.md that does not import AGENTS.md, and stale Covers hints. With `--changed` or `--changed-from-git`, it lists the documents related to the changed files. Then it checks the paths, commands and versions that those documents name. Its facts are advisory. It exits 1 only for a broken required-read link. It skips nested repositories and worktrees, warns when AGENTS.md has no CLAUDE.md, treats CLAUDE.md as the entry point when there is no AGENTS.md, and checks a changed document's own facts. Placeholder, absent and planned paths are not checkable.
- New `skills/rule-maker/DOCS.md`: what belongs where, the claim review and the severity of documentation findings. Two conditions block: a broken link to a required-read document, and a contradiction that is unsafe to build on.
- Rule-maker has three operations: audit (read-only, writes a proposal), apply (only an approved proposal) and check (the script). An audit proposal keeps every safety and boundary rule in the text that loads at session start. It lists each command that writes real data or reaches a real backend as needing the owner's OK.
- Each workflow phase has a short documentation step. Clarify finds the related documents. Specify puts document changes into tickets. Execute updates documents with the code. Deliver runs docs_check and reviews each affected claim as verified, contradicted or not verifiable.
- Shared rules library 1.8.7. The one-word rules modules are renamed to capitals (DESIGN.md, REACT.md and the others) and DOCS.md says one-word document names are written in capitals. `skills/rule-maker/rules/CHANGES.md` lists each change and the project action.

UI:

- A change that a user sees on screen carries a purpose statement. It names who uses the screen, in what situation, their goal and what must stand out. It comes from CONTEXT.md and the code. The agent asks for a missing part that changes the result, and otherwise writes `unknown`.
- DESIGN.md rule 4: an existing element is chosen by the job it does for that user, and the reason is recorded. The job never permits a new style.

Questions:

- Grilling asks only what changes product intent, architecture, risk or an irreversible outcome. Plain engineering choices become stated assumptions that the user can reject at the agreement. Decision questions are multiple choice, with a recommendation and its trade-off. Fact and access requests are asked plainly. The question of DESIGN.md rule 4 keeps its exact words.

One language:

- New `CONTEXT.md` glossary at the repository root. `tools/validate.py` fails on a rejected synonym in skill prose and on a paragraph that repeats across skill files. Reference files now have word budgets, as SKILL.md files already had.
- Wording passes over every skill, README.md, UPGRADE.md and docs/ARCHITECTURE.md. Prose uses American spelling and one term for each concept. Each repeated rule is stated once in its owner file. Release history is removed from instructions. Notes on what a check does not prove moved to `docs/EVALUATION.md`.
- New regression tests: `tests/test_gate_regressions.py`, `tests/test_docs_check.py` and `tests/test_validate_budgets.py`.

Report rework and archive:

- The owner's report rework patch for codebase-map is included. `RENDERER_VERSION` is 2.8.0-rc.36 and `layout_version` is 3.
- A plan report now opens with a status box and "Read first" lines. Then it shows context and scope, goals and non-goals, the design, alternatives, cross-cutting concerns and one card per ticket. Old inputs still render.
- `AUDIT-rc5.md` and `UI-LITE-HANDOFF.md` moved to `docs/archive/`.
- This repository's own rules and documents: CLAUDE.md is the one line `@AGENTS.md`. AGENTS.md gains an index with "Read when" lines, the two check commands, and the four commands that write outside a task's files and need the owner's OK. README.md and docs/EVALUATION.md no longer name `tools/build_source.py` or `tools/fresh_runs.py`, which never existed (the rc.35 entry below names them), and README.md no longer claims GitHub checks. The release ZIP now ships `docs/ARCHITECTURE.md` and `docs/EVALUATION.md`, which README.md links. `CANDIDATE-REVIEW.md`, `RC3-CASES.md` and `CLAUDE-TEST-PROMPT.txt` moved to `docs/archive/` and are no longer in the ZIP.

Limits:

- Five capped headless sessions ran (9 calls, about 2.64 USD at API prices). Passed: a one-line `@AGENTS.md` loads in a fresh session, and a resumed task with an approval for another revision does not build. Partial: at delivery a stale document was sent back, but docs_check was not run. Not shown: the small change end to end (it found the offer-format defect fixed above), and a contradiction stopping a task (a plain prompt did not start the workflow).
- Not verified: interactive Claude Code sessions and Codex. A fixture test of the question rule was partial: the agent also asked one question about a visible change on an existing page. The offline tests and the package validator ran.
- Expected warning: the shared rules copy that the global CLAUDE.md imports (`~/.agents/skills/rule-maker/rules`) differs from the copy in this plugin until the owner updates it. Until then the duplicate guard warns at session start.

## 2.8.0-rc.35 — proportional routing, grounded report drafts and fresh-run harness (2026-11-10)

- Routing distinguishes read-only inspection from plans, changes and task resumption. Explanations and audits do not create records or demand approvals. The existing gates, recovery checkpoint, strict UI reuse and hook authorization remain unchanged.
- Grilling asks consequential unknowns from traced journeys, accepts zero questions for settled requests and does not require a subagent for ordinary factual lookup. Vendored TDD explicitly permits refactor after green; the implement-spec skill is marked reference-only and code review is described as task-scoped.
- `codebase-map/scripts/record_projection.py` optionally freezes record-backed headings and labelled tickets into *new unapproved* JSON drafts, with drift detection and refusal of existing/approved output. Authored graphs, checks and approval still need verification.
- `tools/fresh_runs.py` prepares distinct extracted plugin copies and Git fixtures per case/run, with prompts and rubrics separated. `tools/build_source.py` creates a deterministic full-source ZIP; `tools/build_release.py` still makes the smaller runtime ZIP. Offline regression tests and GitHub CI are added. These are tooling tests, not live Claude/Codex behavior results.
- New hook `hooks/duplicate_skills.py`: at session start it names every second copy of a workflow-axa skill in the personal skills folder or in the project's `.claude/skills` (start folder and parents up to the repository root) and has the agent ask the owner to delete it. The script deletes nothing. While a copy exists, `workflow-clarify`, `workflow-specify` and `workflow-execute` do not load, also when typed as a slash command. A bare duplicate name does not load through the Skill tool, and a typed bare name such as `/tdd` is not stopped. A user message that is only "continue with duplicates" lifts the pause for that session, for at most 12 hours. While it is lifted, the session-start note still names the copies and says that the pause is lifted. A cache folder that refuses writes keeps the pause, and the way out is to delete the copies. It also warns, without pausing, when the shared rules folder the global CLAUDE.md imports differs from the plugin's. Needs Python. Does not run on Codex.
- Docs now start with usage rather than historical release notes; `docs/ARCHITECTURE.md` names ownership and proportionate routes, `docs/EVALUATION.md` states the fresh-session acceptance process. Shared rules library 1.8.5 and all 21 skill folders remain unchanged in count; there is no forced migration of historical reports.

## 2.8.0-rc.34 — continue and answers go through the strict approval rule (2026-11-08)

- phase gate: "continue"/"resume" no longer bypass the question and hold checks ("continue the task tomorrow", "continue?" and "continue working on the plan" keep a pause); a bare continue/resume, "continue the approved task" or "continue <task folder>" still resume. Typed answers keep their question mark. A message whose answers say "Stop" and then "Implement it" keeps the live pause. The consent check uses the same rule instead of any word "continue". More clear approvals pass ("Approved. Go.", "implement r1", "do it", "approved implement it now", "aproved", "goedgekeurd", "ga je gang"); "ship it" does not, because it can mean deploy. A message whose answers mix an approval with a hold ("approved r1" plus "wait for QA") keeps the pause, and a resume counts only for its own task. A question in any part of a message holds it, and a message starting with "wait", "hold on", "not yet", "nog niet" or "wacht" pauses again after a go. `STATE_VERSION` 20. Found by the fourth, fifth and sixth independent reviews; the sixth found no blocking false resume.

## 2.8.0-rc.33 — review fixes for kit screens and the approval rule (2026-11-08)

- phase gate: the approval that lifts a plan-only pause is now deny-by-default. The first real phrase must be one explicit approval ("approved", "approve it", "implement it", "build it", "go ahead", "approved r1"); later phrases may only be push/commit limits, plan references, a repeated build request or a report-back request; any hold word (not, wait, first, later, weekdays, nvm, Dutch nog/niet/wacht/morgen, …) or a question mark keeps the pause. Each message's intent is stored from its raw text (a stored message loses its "?"), and `STATE_VERSION` is 18 so older caches are rebuilt. Found by three independent reviews of rc.32.
- kit screens: screen markup may not use comments, `<!...>` declarations or self-closing normal tags (the parser and the browser read them differently, which could hide new CSS); the report's kit data escapes every `<`; a kit screen refuses `sketch_reason`.
- kit_snapshot: inline-style `url()` values are inlined; attributes naming the kit site are dropped and any remaining mention of the address is removed; other sites are blocked for the whole browser context, service workers are blocked and WebSockets are closed; bad `--width` or an existing output file stop before the browser starts; a literal placeholder in page text no longer crashes the merge.

## 2.8.0-rc.32 — an approval lifts a plan-only pause (2026-11-08)

- phase gate: after a plan-only request ("write the plan, then stop; do not implement") the owner's approval that asks for the build ("Approved: plan r1. Implement it now", "approve it", "implement it", "go ahead") now lifts the pause. Before, only a message starting with "continue" or "resume" did, so the kit-preview test builds on Hooqd and Cheflabels were refused after a clear approval. Negated forms ("approve the plan but don't implement yet") still pause.

## 2.8.0-rc.31 — kit screens: plan reports show the real kit (2026-11-08)

- codebase-map: UI plan reports show **kit screens** instead of drawn sketches when the project has a design kit. `scripts/kit_snapshot.py` saves the developer's rendered local kit page (any stack that renders in Chromium: Blade, Angular/Ionic, React) through Python Playwright and the installed Edge or Chrome, blocking every other site. It keeps open shadow roots as declarative shadow DOM, inlines the stylesheets and only the fonts the page loaded, and never writes the kit address. `--width` sets the window width (1280 desktop, 390 phone apps); several kit addresses merge into one snapshot; `--click` opens examples the kit shows only after a click.
- The agent composes every current and proposed screen from kit elements copied whole, with fake text; the report shows them live in sandboxed frames (no scripts; inlined fonts and Typekit only), small in the flow and full size fitted to the column. The renderer refuses a screen that uses any tag, class, inline style or image the kit does not have (classes the kit's CSS defines count), or a web component copied without its shadow style, and names each one. A sketch next to kit screens needs `sketch_reason` naming the missing kit part.
- ui-design, workflow-specify and codebase-map point to kit screens first; sketches remain for projects without a kit. Tested with fresh runs on Intervat (Blade), Cheflabels (Ionic) and Hooqd (React/Tamagui).

## 2.8.0-rc.30 — DESIGN.md names no local address (2026-11-08)

- ui-design LIVE-KIT: DESIGN.md names no machine-specific local address, port or web-server setup; it says to open `/design-kit` on the reader's own local build, and an agent that does not know the address finds it or asks. Kit runs had written the owner's local hostnames and temporary ports into DESIGN.md, which other developers do not share.

## 2.8.0-rc.29 — kit labels stay with their variant; widgets show their editor (2026-11-08)

- ui-design LIVE-KIT: each variant and its label are grouped in one existing wrapper so the label sits visibly closer to its own variant than to the next, framed variants included; third-party widgets show their open interface (a date picker's calendar, a cropper's editor, not only its preview) or exclude that state with its reason; nothing extra sits beside a variant unless its label names it. On rc.28 four independent reviewers found labels that read as belonging to the next card, toast or list, and an extra textarea beside open selects; after these fixes all four found no blocking defect.

## 2.8.0-rc.28 — the approval gate stops asking twice; kit parts and states (2026-11-08)

- phase gate (Putten task): messages typed while the agent works count as the owner's answer; a bold or code-marked task path still presents the plan; "no repor"-style typos decline the report; record-helper writes through a shell variable and handoff notes to another or paused task no longer switch the current task; a recorded lightweight edit may be committed when the owner asks for the commit and only its files changed (push and other git writes unchanged); blocks caused by how the approval is recorded say exactly what to fix instead of asking the owner again. On rc.20 the owner approved one plan four or five times before one commit went through.
- ui-design LIVE-KIT: a part used only inside one parent is labelled inside the parent's example, never a separate example repeating the parent; each element's state classes come from its stylesheet and every state renders, active items among their siblings, third-party pickers and croppers open or excluded with a reason; colour swatches only when an existing element can show one; reviewers see at most about 50 segments each. On rc.27 four independent reviewers failed a fresh kit for part-of-element duplicates, unshown loading, select, cropper and picker states, and an invisible lone active item.

## 2.8.0-rc.27 — kit states shown open; plans named relative to their task (2026-11-08)

- ui-design LIVE-KIT: colour tokens show swatches; every icon class shows its glyph, aliases included; labels are exact classes or props, never descriptions; every state is its own variant, so dropdowns, multi-selects, croppers and loading states render open or active; variants share one wrapper; dialogs are filled. The visual review steps by the viewport height minus any fixed header and gets the anatomy as its checklist. On rc.26 a fresh run passed six internal reviews, yet two independent reviewers found empty icon slots, closed dropdowns, half-empty dialogs and prose labels, and the fixed header hid a strip at every seam.
- phase gate: a plan report named relative to the current task (`reviews/plan-r2.html`) counts as presented when it exists in that task's folder. On rc.26 a real approval was refused and had to be reconfirmed.
- workflow TASK-FOLDER: a waiver needs the user's own words; a non-interactive session or a request for a finished result is never one. On rc.26 a fresh run wrote a waived Approval line from the prompt; the hook refused it.

## 2.8.0-rc.26 — one task across repositories; kit examples stay elements (2026-11-08)

- phase gate: a task whose records live in one repository (Core) now covers its approved edits in sibling repositories (clients, modules) when the session works there; the approval and write paths still apply, and linked worktrees of one repository still never borrow records. On rc.25 a fresh kit run had approved client edits refused because the client repository held no copy of the plan.
- ui-design LIVE-KIT: example titles name the element, never a module, client or page; one icons example; definition lines are one short line with no caller lists or findings; overlays are placed in the page flow, never opened with their script and copied, and nothing sits fixed over content at any moment, page load included; fake text fits its space; no raw keys anywhere in the markup; a note never excuses a defect. The visual review covers gapless segments and the first seconds after load. On rc.25 an independent review failed the kit for an empty list dialog, dialogs flashing over the page on load, a loader over the top bar, paragraph definitions and module-named examples.

## 2.8.0-rc.25 — kit anatomy overrides older kit decisions (2026-11-07)

- ui-design LIVE-KIT: an older task's recorded tabs, example picker, one-at-a-time view, coverage or index page, full-page previews or preview server do not carry forward; a new kit task reopens them under the one-page anatomy. Coverage is the generated test, never a page. On rc.24 a fresh run resumed an older preview task and planned tabs, a picker and a Coverage category.

## 2.8.0-rc.24 — kit examples render correctly and are visually reviewed (2026-11-07)

- ui-design LIVE-KIT: labels are exact classes or props under their own variant, never prose; each icon is rendered with its class; page shells contribute elements, never whole pages; overlays render open; sticky elements cannot cover others; no empty, unstyled, clipped or placeholder-text examples and no duplicates. Done-when requires a full top-to-bottom screenshot review, repeated until clean. On rc.23 an independent review of a fresh kit found bulk icon lists, prose labels, whole-page examples, trigger-only modals, empty examples and leaked "Laravel::" keys.

## 2.8.0-rc.23 — kit requests reach ui-design; reference kits lend definitions, not navigation (2026-11-07)

- ui-design description now names building, setting up or checking a design kit, so a plain "build the design kit" prompt loads it. On rc.22 a fresh run never loaded workflow or ui-design.
- LIVE-KIT: a reference kit the owner points to supplies its element definitions, class labels, variants and DESIGN.md sections; its tabs, example picker, one-at-a-time views and full-page previews are never copied. The rc.22 run copied the Cheflabels tabs and picker.

## 2.8.0-rc.22 — every kit example defines its classes (2026-11-07)

- ui-design LIVE-KIT: one example per component and per repeated pattern; each shows a definition line (source plus base `tag.class` and modifiers) and a class or prop label on every variant, instead of a bulk class list. Tokens and icons come first. Server-dependent components load their real page's stylesheets and scripts. Done-when adds a visual check of the labels and requires each DESIGN.md to follow `templates/DESIGN.md`. On rc.21 a fresh run produced bulk `Patterns:` captions and a how-it-works DESIGN.md.

## 2.8.0-rc.21 — one-page kit rule stated where setup reads it (2026-11-07)

- ui-design KIT.md setup step and LIVE-KIT anatomy: no per-client or per-module sections, no framed page previews; a view with its own layout contributes its elements to the groups; email and PDF views are excluded as non-screen UI. On rc.20 a fresh kit run read the rule but still recommended module sections and framed page previews.

## 2.8.0-rc.20 — one stacked kit page grouped by element type (2026-11-07)

- ui-design LIVE-KIT: the kit is one page where components and repeated elements appear one under another, grouped by element type (actions, forms, lists, overlays, feedback, icons, layout), never by owner, module or page. Module and client components join the same groups. No per-module tabs, whole-page sub-pages or index page; coverage is a generated project test. Replaces the rc.19 index category.

## 2.8.0-rc.19 — element index visible on the kit page (2026-11-07)

- ui-design LIVE-KIT: the generated element index is both the coverage check and its own category on the kit page. Two fresh kit runs built only the check until the owner asked to see the index.

## 2.8.0-rc.18 — kit "done when" checks against the served app (2026-11-07)

- ui-design LIVE-KIT: a kit is done only when the served build is current, every category and sub-page opens logged out in a real browser without server or console errors or outside requests (owner-allowed services excepted; CDN modules get local stand-ins), write actions are stopped, and the production configuration has no kit route. A fresh kit run on rc.17 needed a fix round for exactly these.

## 2.8.0-rc.17 — mimic question without alternatives (2026-11-06)

- Shared rules 1.8.5: after the exact question, list only same-tag existing elements, nothing else. On rc.16 a fresh Claude session asked the exact question but still listed plain HTML and "add a style yourself".

## 2.8.0-rc.16 — exact mimic question in the always-loaded rules (2026-11-06)

- Shared rules 1.8.4: CORE.md now states the exact no-match question and the allowed options. A fresh Claude session asked for a "tiny" badge edit skipped the ui-design skill and offered new CSS and plain HTML as options; Codex asked the exact question.

## 2.8.0-rc.15 — one in-app design kit with a fixed shape (2026-11-06)

- ui-design: the default kit is one development-only page inside the real application (for example `/design-kit`), registered only in development, outside login, using the real layout and styles; one per application or client build, including its overrides and enabled modules. A separate preview server needs a stated reason.
- New LIVE-KIT section "Page anatomy and coverage": per example a title, a caption naming the exact `tag.class` patterns and variants, then real instances in their real wrappers; server-dependent components render with fixture data. Every component and every element pattern used twice or more must be in the kit or excluded with a reason, checked by a generated element index.
- New `templates/DESIGN.md`: the default shape for a project's design-decision record (intent, source of truth, access, approval, reuse rules, caller-inferred usage guidance, findings, history), with no CSS values or inventories.

## 2.8.0-rc.14 — single-command recovery after a shell denial (2026-11-06)

- Workflow RULES.md: a denied shell command refuses only that command. Run each required helper alone, as one command, before reporting that it cannot run. The rc.13 Claude evaluation (P70) and P67 both stopped after one denied compound command although the single helper commands were allowed.

## 2.8.0-rc.13 — record and required-read guards (2026-11-06)

- In active Claude workflow sessions, reject direct Write, Edit and MultiEdit of canonical task records before bytes change. Use `record.py` instead. Inactive sessions and other paths are unchanged.
- Require a complete read of the flowchart design guide before workflow report validation or rendering.
- Honor optional required-read declarations in the project root AGENTS.md or CLAUDE.md. Entering specify, execute or deliver, and report validation or rendering, wait until each declared file was read whole in the current context. The PreToolUse matcher now includes Skill. The package AGENTS.md declares tests/README.md.
- Make superseded review cleanup in VISUAL-REVIEW.md the single report retention rule. Delivery reuses an unchanged delivery snapshot.
- Shared rules 1.8.3 document required-read declarations in READINESS.md.
- Native Claude CLI and Codex evaluation is pending. It runs after publication on the installed copy; see VALIDATION.md.

## 2.8.0-rc.12 — report preflight and release verification (2026-11-06)

- Add read-only `--validate-input` to the existing report renderer. Reuse schema, source, size and wording checks without files, Python helper caches or browser opening. Existing render and protected replacement behavior stays unchanged.
- Validate before recording the final report path, then save the approval-wait checkpoint before the last check and render.
- Synchronize renderer and authored-scenario version metadata with the package. Preserve historical baselines and every unrun scenario result.
- Repair the parallel append test's pipe handling and child cleanup. Keep its successful-write and lock-refusal assertions. No record.py runtime change.

## 2.8.0-rc.11 — superseded review cleanup (2026-11-06)

- Ask once whether to delete named superseded review files after their replacement is accepted. Reuse one filename for unpresented drafts.
- Preserve active approval dependencies and necessary evidence with stated reasons; reconcile current links before owner-approved deletion. No automatic deletion or changes to other checkouts.

## 2.8.0-rc.10 — development-only preview access (2026-11-06)

- Require kit and developer previews outside login and account initialization in development. Use local synthetic data without backend access.
- Exclude preview routes and preview-only imports from production; hidden links and post-import redirects are insufficient. Verify direct URLs and production output.
- Existing application routes require scoped revisions. This guidance does not itself change applications or prove their build exclusion.

## 2.8.0-rc.9 — isolated preview verification (2026-11-06)

- Check real provider initialization, shell readiness and served-module freshness in isolated previews. Preserve watcher exclusions and separate fixture failures from application defects.
- Altinstar real-component browser interactions pass after fixing the fixture. Narrow desktop-brand layout still clips; no responsiveness or release acceptance claimed.
- Documentation-only correction; hook behavior unchanged.

## 2.8.0-rc.8 — revision naming (2026-11-06)

- Document the existing r1, r2 revision convention before plan generation. Preserve historical report bytes and require explicit owner authority when reconciling another label.
- No hook change. Native Claude recovered the unchanged Hooqd plan after explicit identity reconciliation and began the scoped implementation. Broader project acceptance remains partial.

## 2.8.0-rc.7 — focused retrospective fixes (2026-11-06)

- Separate approval checkpoint status from the quoted owner answer, so pending visual acceptance does not reject an approved implementation. Preserve report fingerprints, quote provenance and refusal/withdrawal checks.
- Handle modern transcript records in the retrospective digest and count host permission denials separately.
- Add regression tests. Candidate suite: 879 passed, 13 skipped; native Claude confirms the conditional approval permits its scoped write. Broader project evaluation remains partial.

## 2.8.0-rc.6 — live evaluation repairs (2026-11-05)

- Preserve real framework identifiers in reused-element references; accept SwatchTile and Form.Group without replacing them with inferred HTML tags. References remain escaped, bounded and tied to source records.
- Return a clear screenshot failure on browser timeout, preserve earlier captures and start no retry.
- Route a resumed setup answer to rule-maker before drafting project rules.
- Add regressions for exact component names, invalid expressions and first/second capture timeouts. Live five-project evaluation remains partial.

## 2.8.0-rc.5 — source-backed examples (2026-11-05)

- Allow approved minimal framework examples and registration using real components and existing markup patterns; setup alone still grants no implementation authority.
- Verify claimed variants against renderers and real callers before promising coverage.
- Capture after presentation and finite transitions complete; compare equivalent caller contexts and disclose unsupported examples.
- No new tooling, dependencies, styling or enforcement claims. Five-project live evaluation remains pending.

## 2.8.0-rc.4 — session recovery candidate (2026-11-05)

- Distinguish report revisions from requirement IDs. Bind report/chat approvals and withdrawals to their actual workspace/task.
- Reject incompatible registration protocols with recovery guidance; preserve fingerprint and real-consent requirements.
- Accept a report-linked question only after its matching successful host answer; never accept thinking or question existence.
- Keep workflow Stop silent at approval waits, document bounded host goals and explicit stale-goal recovery.
- Recognise conservative whole-file shell/Python reads with successful complete tool results; reject conditional, partial and failed reads.
- Preserve UI-lite work; correct its legacy snapshot expectation for the sole explicit frame-denial CSP addition.
- Candidate only: no active installation, external project migration or publication. Live-host and E2 acceptance remain distinct.

## 2.8.0-rc.3 — readable tickets and explicit exceptions (2026-11-04)

- Replace dense TODO example with labelled ticket blocks. Use existing qualified IDs, preserve history and separate implemented, verified, blocked and owner-closed outcomes. `open_items` and `record tick` support both forms; ambiguous IDs and explicit incomplete verification are refused rather than guessed.
- Require an identifiable paid-batch cap and accounting scope, including orchestration/review/retro; no default $40, unresolved placeholder, blanket recommendation consent or unlimited retries. This is a policy, not provider billing enforcement.
- Clarify D14: no plain-HTML recommendation and no generic yes treated as the exception. Legitimate explicit owner instructions remain; no CSS permission added.
- Accept a narrowly evidenced legacy report identity without a fabricated numeric revision; unresolved scope/provenance routes to resume/clarify/specify, never editing the hook.
- Resolve partial-read paths from the actual install root instead of the basename. Support quoted spaces, Git Bash drive forms and relative paths; remove the test workaround which renamed a copy to workflow-axa.
- Keep 21 skills, bundled upstream methods and report appearance. Rules 1.8.2 records the permission clarification. No application/project files or existing history migrated.
- Supply a candidate-only test handoff and six live cases. Local checks do not prove live agent compliance.

## 2.8.0-rc.2 — 2026-11-04 — comparison candidate

- Preserve existing hardening; verify the supplied baseline before changing it. No release acceptance or paid/live evaluation approval is inferred from the screenshots.
- A phase load or report file write is not report presentation. Match the full human answer, including conditions, after the identified report (or an explicitly waived task/revision-bound textual plan). Never permit a later report to borrow an earlier answer.
- Recognise narrowly defined direct stop/hold requests, while allowing handoff records. Do not force another read/review cycle after a recognised stop. This is not a general natural-language intent classifier or sandbox.
- Baseline matching includes exact command text and working directory. Unknown environment evidence and malformed records do not claim verified reuse. The helper does not attest that tests were run.
- Consolidate readiness; preserve legacy reference paths. Shorten phase-loading reminders; load UI and test-first details only when applicable. Cosmetic punctuation alone no longer forces another agent turn. Keep independent review, approval and questioning safeguards.
- Archive old installation detail under UPGRADE history, retain the handoff template and all existing task history, bundled specialist text, UI policy and visual renderer. No new skill dependency or framework upgrade.
- Package workflow-axa 2.8.0-rc.2, shared rules 1.8.1. Actual measured results and limitations: VALIDATION.md. Source and lean-install archives are separate.

## 2.8.0-rc.1 — 2026-11-02

Modular engineering workflow. Builds on 2.7.0-rc.8; its strict UI policy, artifact policy and Windows fixes are carried forward. Shared rules library 1.8.0 (rc.8 had 1.6.0; `skills/rule-maker/rules/CHANGES.md` lists what changed for projects).

Audit hardening (2026-11-03, same version; task `docs/plans/2026-11-03-audit-hardening/`):
- Approval gate: after `/workflow`, the `phase_gate.py` hook allows code edits and git writes only when the current task's PLAN.md Approval line approves a revision and quotes words found in a real user message, or a Lightweight edit line names the file. Loading a phase grants nothing; another task's approval does not count. It also watches PowerShell and MCP write tools and more shell writes. Command-text filtering is advice, not a security boundary (SETUP.md, "What the hooks enforce").
- Safe records: `record.py` writes through a temporary file and a replace, refuses a file that changed since it was read, creates new files exclusively, keeps BOM and line endings, and ticks only the exact ticket ID.
- Stop routes: stopped, paused and cancelled states. "Stop" goes to a partial delivery with no review loop and never back to execution on its own; the handoff names changed files, what was verified, what remains and the next safe action.
- Baselines by test name: `workflow/scripts/compare_failures.py` compares failing tests by identity, so five old failures becoming four old plus one new reports one new failure. A baseline is reused only while its command, commit, diff and environment match.
- Report wording: uncertainty, permission and proposal words keep their meaning; the wording check runs before a report is written; a report the task records name as presented or approved is never replaced.
- Small route: one ticket with named files and no interface, data, dependency or security change gets one builder and one independent review, and leaves the route when it turns risky.
- Portability: tests build paths from the checkout root instead of assuming a path without spaces.
- Docs and release: root `LICENSE` (MIT). `tools/verification_summary.py` generates VALIDATION's "Current verification" section (commit, tree state, environment, commands, totals); older results moved under a History heading. `tools/validate.py` rejects skill counts and package or rules versions in README, this entry, UPGRADE and VENDORED-SKILLS that differ from the manifests. `tools/build_release.py` builds the ZIP from an explicit include list. Counts corrected: 21 skills, nine vendored, rules 1.8.0.
- Results: VALIDATION.md, section "Current verification". Live host acceptance (ticket T9) is reported separately.

Modular workflow:
- Twelve workflow-axa skills (21 skills with the nine vendored ones below). `/workflow` becomes a router that reads the task's records and selects the next phase. Four new phase skills own the procedure: `workflow-clarify` (journeys, decision check, behavior agreement), `workflow-specify` (vertical tickets, dependencies, test seams, HTML plan), `workflow-execute` (ready-ticket loop, test-first slices, Standards/Spec ticket review, integration and whole-feature review) and `workflow-deliver` (evidence reconciliation and final delivery record). Each enforces its own entry guard and reads the shared policies in the installed `workflow` folder; no policy is copied per skill.
- Two approval gates for substantive work: agreement on behavior and scope (PLAN plus chat), then implementation approval of the specification, tickets, test strategy and HTML report. Agreement never authorizes code. Valid single-gate approvals from earlier versions keep their recorded scope; explicit waivers are recorded as bounded waivers. The lightweight-edit route is retained.
- Status and resumption read both gates. Material changes reopen only the affected agreement items or tickets.
- WRITING.md stays the single human-facing writing policy, with an added meaning-preservation check and reader reconstruction; Matt's `writing-for-agents` governs agent-document structure. No writing dependency is added.
- `workflow-execute` is a local adaptation of Implement Spec's ticket graph without automatic Git, worktree, merge or tracker actions; upstream invocation flags are untouched.
- codebase-map: optional, additive `task_report` object in report schema 2 (request, agreement, specification, tickets, decisions, risks, checks, acceptance results, delivery and completion state), validated and rendered by a sibling `task_report.py` helper with scoped `task-report.css`. Reports without it render as before; existing report assets, graph geometry and security checks are retained. Contract: `skills/codebase-map/TASK-REPORT.md`.
- Validator and metadata register all 21 skills with per-skill word budgets.
- Fixes from independent Codex/Claude review and live evaluations: the router invokes the phase skill and never runs a phase from its table (an evaluation run skipped gate one without this); legacy single-gate tasks are classified before routing; stopped or blocked execution routes to delivery; phase skills read only their sibling `../workflow/` folder; clarification asks only after the affected callers are traced; reviewers are chosen by what changed (Matt `code-review` for code, never a same-named built-in); lightweight edits keep one review; UI tickets apply ui-design VERIFY.md; the routing template and ChatGPT prompts name both gates.
- `task_report`: a complete delivery now also needs every ticket closed, every requirement covered, no open decision and a passed review; agreement may be `legacy`/`not-required`; checks may be `stale`; descoped criteria are `superseded`.
- Vendored specialists: Matt Pocock's `grilling`, `tdd`, `code-review`, `writing-for-agents`, `codebase-design`, `domain-modeling`, `implement-spec` and `retro` are vendored as separate skills at a pinned commit (MIT, `LICENSE` in each folder; provenance and update procedure in VENDORED-SKILLS.md, regenerated by `tools/vendor_specialists.py`). Each keeps the upstream text and ends with a workflow-axa adaptation that replaces the former adapter rules. Phases load their sibling copies, so upstream changes, removals or same-named installs (including a host's built-in `code-review`) no longer change the workflow. `retro` ships `scripts/digest_sessions.py` for large session logs. `simple-english` (AminBlg/SimpleEnglish 2.1.1, MIT) is vendored the same way and is used for every HTML report and delivery message (owner request, 2026-11-03).
- Matt-style rewrite of the router, the four phases and their references (about a third shorter; every gate and safety rule kept and test-guarded). Reports with `task_report` use a reader-first layout: one status sentence, what you're approving, how it works, what changes, one card per ticket, how we'll know it works, risks; technical details collapsed. Legacy reports render unchanged.
- From a retro over 55 real sessions: `workflow/scripts/open_items.py` lists open, blocked and evidence-less ticked items across task folders (used by task-status and deliver); turns end with a Running / Waiting on you / Done line and never while own work runs unattended; handoff messages are generated from the records; ready tickets with disjoint files start in parallel; user-visible changes are never delegated details and agent-made choices are listed at delivery; standing answers are checked before asking; steps needing a person are marked and batched.
- A small change with nothing left open may ask for both gates in one message; only an explicit yes to both records both (owner decision).
- Execute records a baseline run of each ticket's check before changing code and asks before a repair that changes the approved approach or anything user-visible; delivery needs its snapshot or the user's recorded refusal.
- Tooling from the evaluation retro: `workflow/scripts/record.py` (line-ending-safe record edits), renderer errors that name the node/edge and the limit, and `codebase-map/scripts/screenshot_report.py` (screenshots with the installed Edge/Chrome).
- Hardened from live runs: the router invokes the phase skill first and asks only task-identity questions itself; visible changes are never lightweight; the HTML plan report accompanies every plan approval unless the user declines it; independent review via a fresh subagent when available; execution ends with `workflow-deliver`.
- Results: VALIDATION.md, section "Current verification".

## 2.7.0-rc.8 — 2026-11-02

rc.7 content and its strict UI policy are unchanged. This release only adds Windows verification fixes found while validating rc.7 on Windows:
- `check_design_kit.py` and `inspect_kit_index.py` now report a `~` root with no resolvable home as BLOCKED (exit 2) instead of crashing with a traceback.
- The design-kit symlink test now uses the shared link helper: it skips only on the observed missing-privilege error and lets other errors propagate.
- Rules library 1.6.0 is unchanged.

## 2.7.0-rc.7 — 2026-10-30

- Shared rules library 1.6.0. Owner-requested strict application UI reuse: no agent-authored HTML/templates/JSX structure, CSS, inline styles or visual substitutes. Removes ordinary plain-markup/design-authoring fallback permissions while preserving history and logic-only repairs.
- Exact component/pattern selections in the existing HTML screen details; captured image/input fingerprints, variants/states, scope, example and transitive catalogue references validated. Missing provenance cannot create an approval-ready application UI report.
- Code-backed live-kit guide and optional read-only local Storybook v4/v5 index inspector. No app/gallery creation, Storybook installation, background sync, external skill or claimed real project kit.
- Existing non-JSON catalogues can be projected inside report input; no mandatory duplicate inventory. Removed/changed sources block affected reuse and old report captures stay unchanged.
- Raw markup-construction diff cues, negative tests, real browser verification and an explicitly unexecuted live-host scenario suite. Existing report CSS/JS/UI assets, Matt catalogue and previous task history preserved.
- Complete eight-skill replacement; see UPGRADE.md for stricter semantics and legacy report limits. No application/host files changed here.

## 2.7.0-rc.6 — 2026-10-30

- Audited the supplied rc.5 source against rc.4 and reran its package tests. Retained the Windows home handling, strict CRLF diagnosis, byte-preserving manifest writes and owner-approved shared TypeScript rule.
- Optional UI screen flows are rendered inside the existing full editorial HTML report, not a replacement dashboard. Existing report.css/report.js stay byte-identical; non-UI JSON remains compatible.
- Show source-backed static PNG component captures or explicitly authorised labelled schematics, linked screen transitions, control-level design decisions and enlarged evidence/details. No arbitrary app HTML, CSS, scripts, remote URLs or approval callbacks execute.
- Task design source/mode must be established before new substantive UI work; DESIGN.md alone does not choose the source. Explicit task choices and unchanged resumes do not need repetitive questions. Same boundary for ordinary prompts and workflow tasks.
- Installation audits now report unexpected files inside the eight owned skill folders. They do not touch unrelated external skills or delete anything.
- Preserve raw-byte LF integrity while exempting binary assets from Git text conversion. Report manifests now identify this renderer release instead of the stale 2.6.0 label.
- Includes the original historical R2 report unchanged, an additive R2 sample, and a complete synthetic UI-workflow report. Historical deployment/approval claims are not relabelled as current verification.


## 2.7.0-rc.5 — 2026-10-30

- Keep installed rule bytes verifiable on Windows. `.gitattributes` keeps `skills/` and `.claude-plugin/` LF on every checkout, even with `core.autocrlf=true`. The manifest writer writes bytes, so it can no longer emit CRLF.
- Diagnose CRLF-only copies without weakening integrity. `audit_installation.py` lists `line_ending_only` files (the state stays DRIFT). Activation and readiness still refuse, and name the first CRLF-only file. Real edits remain "Mixed/modified".
- Fix Windows home handling in `global_policy.py`, `activate_rules.py` and `audit_installation.py`. Home is resolved only when a selected host still needs a default, and a missing or unexpandable home is a controlled error.
- Document byte-for-byte installation and the two-step check: the package's `--candidate` compares bytes, then the installed copy's `--check-global` verifies the route. Also documented: the shared baseline scope and the unsigned-provenance limit.
- Shared TypeScript rule (rules library 1.4.0): no nested conditional expressions in new or meaningfully changed code; no mandated abstraction.
- Tests: CRLF-only vs hidden-edit, LF manifest, checkout-policy and home-resolution regressions, each with a negative case. Windows junctions exercise directory-link rejection. File-symlink and POSIX-mode checks skip with explicit "unverified here" reasons. Unrelated link errors propagate.

## 2.7.0-rc.4 — 2026-10-30

- Separate requested full rules audits from scoped readiness, including policy/memory conflicts and explicit coverage/loading limits.
- Add read-only comparison of named installations and global references; preserve activation helpers and host permissions.
- Add Angular, Ionic and Capacitor rules/configuration facts, correct React Compiler context and operation/verification boundaries.
- Bundle project design-kit lifecycle, optional catalogue templates and a read-only selection/scope/source-freshness checker. No invented project visuals or new external dependencies.
- Preserve eight skills, Matt integrations, grilling, artifact policy, historical records and the approved flowchart renderer/assets.
- Add tooling regressions and authored live scenarios; see VALIDATION.md for observed results and untested hosts.

## 2.7.0-rc.3 — 2026-10-30

- Add local ui-design as the eighth skill, automatically routed for application UI and ordinary globally guided work.
- Introduce functionality-only default, scoped approved-kit and explicitly authorised design-authoring. No guessed styling via existing classes, utility combinations, props or native/rendered paths.
- Preserve existing appearance, require authorised preview placement for design-pending UI, and distinguish behaviour, design acceptance and release readiness in existing records.
- Keep the local flowchart report exemption narrow; renderer/assets unchanged. No external design dependency or automatic kit/preview creation.
- Add read-only unified-diff triage, mechanical regressions and 32 unexecuted live-host scenarios. The helper does not grant approval or prove styling compliance.
- Shared rules become 1.2.0. Existing activation helpers, Matt catalogue entries, proactive questioning, artifact policy and framework/version tooling are retained.

## 2.7.0-rc.2 — 2026-10-30

- Strengthen shared core semantics; add conditionally loaded data, lifetime, reliability, testing, security, performance and compatibility rules with examples/checks and primary-source leads.
- Add PHP/Laravel and actual-Rust guidance; keep common principles separate from framework/version-specific mechanisms.
- Add read-only static version facts for scoped JS/npm, Composer/Laravel and Unity; report unsupported formats and actual-runtime uncertainty rather than guessing compatibility.
- Fingerprint Composer/Cargo/runtime marker and additional JS lock inputs in readiness. Old assessments must be refreshed; task histories and approval records do not migrate.
- Connect selected engineering/version rules to existing planning, review and doctor routes. Keep the seven skills, Matt integrations, grilling, local viewer and artifact policy.
- Shared library is 1.1.0; requires a complete package update. Global-reference helper is unchanged. No project rewrites, dependency installs/upgrades, automatic updater or host action blocker.
- Candidate status retained: live Claude/Codex behaviour is not established by mechanical tests.

## 2.7.0-rc.1 — 2026-10-29

- Add mandatory rules-readiness before substantive planning/application work, even without prior rule-maker setup. Existing adequate rules are accepted; gaps stop for setup, bounded explicit exception, read-only work or stop.
- Add one local rule-maker with centrally referenced core/framework standards; no per-project rulebook copies and no new external specialist.
- Separate setup, rules readiness, task approval and enforcement. Cover bootstrap, stale/partial/conflicting rules, resumption, scope changes, delegated work, trust and unknown states.
- Add preview/apply/check global reference activation preserving existing instructions and a read-only declared-assessment/freshness checker. No host hooks, silent updates, app rewrites or bulk migrations.
- Retain local flowchart renderer/assets, artifact policy, all Matt entries and historical records. Candidate pending live host/model acceptance; no zero-drift guarantee.


## 2.6.0 — 2026-10-29

- Build from the owner's supplied workflow-axa(1).zip (2.5.0), not an older generated copy. Preserve the six skills, Matt's integrations, proactive grilling, global artifact policy and original flowchart geometry.
- Separate current approval, implementation and verification/owner acceptance. Keep one current checkpoint, short TODOs and detailed evidence in their existing owners; do not repeat live totals or create CURRENT/HANDOFF/revision tracker files.
- Define meaningful plan revisions versus progress, retries and session switches. Add a compact change/reason/authority log in existing records; preserve old identifiers, review/phase aliases and partial supersession.
- Forward-only adoption: new tasks use the clarified structure; authorised resumption reconciles only that task; legacy STATUS.md/inline decisions remain supported. No bulk rewrite, renaming, missing-review reconstruction or automatic deletion.
- Keep presented reviews immutable. Add optional sourced checkpoint/revision/outcome fields to schema 2, and a requested task-overview presentation that does not ask for or grant approval. Old schema-2 inputs remain valid and old HTML freshness checks remain available.
- Retain the uploaded DIAGRAM-DESIGN.md filename as a compatibility pointer to the local guide; its stale external-install instructions are superseded.
- Add projection/security/compatibility tests and synthetic legacy-history evaluation cases. Live agent adherence is not inferred from tooling tests.

## 2.5.0 — 2026-10-26

- Add one shared ARTIFACTS.md policy: stable task parents, concurrency-safe child runs, required evidence, reuse of tools and narrowly authorized own-scratch cleanup. No legacy sweep or automatic producer changes.
- Add preview/apply/check global setup for Claude/Codex, preserving existing user instructions, CRLF/BOM and Codex override handling. One deployed policy copy is verified against the packaged source.
- Route all six local skills and delegated workers through the same boundaries; preserve grilling, approval, Matt's routes and local flowchart design.
- Define durable review destinations separately from ignored test output; keep approved reviews and reference images.
- Add setup safety tests and evaluator-only artifact scenarios. Host obedience and project script retention remain explicitly unverified.

## 2.4.0 — workflow utilities and anti-slop review

- Added local `task-status`, `resume-task`, `workflow-doctor` and `plan-review` skills.
- Added `codebase-map explain` for no-assumed-context current-flow explanations.
- Strengthened domain-modeling use before inventing terminology or ownership.
- Added an explicit necessity check for new abstractions/fallbacks/config layers and reinforced the cold-reader check.
- Kept Matt Pocock specialist integrations and the bundled local flowchart unchanged as dependencies.

## 2.3.0 — 2026-10-16

- Proactive grilling for new substantive intent and material scope changes, with sourced decision coverage, partial-answer protection and no repeated interview for unchanged approved work.
- Resolve current/named/related/completed tasks before folder creation; reuse stable records through revisions and ask on ambiguous identity/ownership.
- Plain-language-first questions, plans, HTML and reviews; concrete code/document/report quality examples and cold-reader checks.
- Read-only controlled screenshot capture/comparison and regression cases; preserve the approved local flowchart assets and renderer behavior.
- Evaluator-only behavioral cases and safe task-discovery fixtures for comparing real Claude/Codex sessions against 2.2.1. Live runs are not claimed.
- Optional skill-creator/webapp-testing compatibility notes, not new dependencies; all Matt catalogue entries retained.



## 2.2.1 — local flowchart dependency correction

- Keep Matt Pocock's research, diagnosing-bugs, TDD, code-review, grilling and all other established entries/routes/adapters unchanged. Do not replace their methods with local summaries.
- Move the approved flowchart contract into codebase-map/FLOWCHART-DESIGN.md. Use the bundled renderer/assets directly; no separate diagram-design installation, lookup or invocation.
- Remove only the external diagram-design catalogue entry and visual adapter. Update setup, routing, audit and regression scenarios; retain historical design attribution.
- Preserve schema 2, example source, rendered geometry, editorial CSS/JS and the stop for explicit approval. Bump only the renderer's tool-version metadata.
- Add regression coverage for local guide completeness, Matt-only inventories, old-baseline rejection and standalone no-dependency rendering. Actual checks and host limits are recorded in VALIDATION.md.

## 2.2.0 — flowchart-first editorial reviews (2026-10-14)

- Replace the fixed-height generic component grid with explicit, typed flowchart geometry and the approved editorial style. The feature flow opens first; current comparison, delivery dependencies and structure are separate where useful.
- Add explicit Cathryn Lavery diagram-design routing, provider-aware inventory, dependency/setup instructions and the preapproved offline/system-font design brief. All 27 Matt catalogue entries and grilling are retained.
- Introduce schema 2 for explicit nodes/routes/views and aligned change summaries. Reject overlaps, unsafe connectors/masks, repeated ports and unlabelled decision branches. Preserve existing HTML source-manifest checks; old JSON regeneration requires documented migration.
- Native view/zoom controls and scrolling work without JavaScript; optional script enhances evidence navigation and mouse drag. Source records, requirements, exclusions, acceptance, visible uncertainties and approval authority remain intact.
- Replace old renderer/assets/examples rather than keeping a silent generic-grid fallback. Add regression/browser scenarios and documented validation limits. No upstream installation, application work, Git publication or live-agent pass is implied.


Historical entries describe previous behavior; current instructions live in skills/workflow. Package version labels do not imply a published Git tag or successful live host evaluation.

## 2.1.0 — 2026-10-13

- Ground repository-specific proposals and explanations in inspected current code, with requirement/evidence/gap/task/acceptance mapping and scope limits.
- Add the automatic substantive-work visual approval gate after PLAN/TODO preparation; keep grilling for unresolved decisions, not implementation authorization.
- Add independently callable codebase-map for current/proposed/compare views. Original offline HTML/SVG renderer, editable JSON, safe text handling, pan/zoom/fit, evidence/task links and supplied-source drift checks; no Miro account or CDN.
- Add a reviewed project-routing template and fresh-session implicit-invocation setup tests. Template files do not configure a user's project automatically.
- Register/install two local skills; retain Matt's 27-entry historical inventory, 11 explicit specialist routes and no automatic installs or Git actions.
- Extend recovery, approval provenance, auditing, negative test fixtures and browser/package validation. Live Claude/Codex model behavior is not asserted by tooling tests.

## 2.0.0 — 2026-10-09

User-requested package release; not published, installed or live host-certified here.

### Added

- Explicit routes to 11 of Matt Pocock's reusable specialist skills, with `grilling` for structured questions rather than optional interview assistance.
- Full 27-skill installation catalogue, one-route-per-host setup guidance, host/source/availability checks and recorded invocation evidence.
- Portable read-only checker for selected/full inventories, duplicate copies, invocation policy, known supporting files and approved local content baselines.
- Compatibility adapters for question timing, existing approval, subagent absence, existing docs, uncommitted review, prototype cleanup and no automatic commits/publication.
- Specialist tooling regression tests and seven new staged behavioral scenarios (22 main scenarios total).

### Changed

- Workflow, questions, records, audit, prompt examples and README consistently require the applicable installed specialist rather than silently recreating it.
- Missing/disabled/ambiguous/changed selected skills block dependent work or use a previously approved explicit fallback; unrelated work may continue.
- Reuse approved test seams and task scope across specialist calls; host changes recheck capability without reopening settled product approval.
- The synthetic approved fixture explicitly records test seams for the TDD integration exercise.

### Boundaries

- One user-facing workflow, no vendored upstream skill stack, automatic installations, invented native dependency keys or commits/pushes.
- `grill-me` and other user-only upstream workflows stay user-invoked. Installation and a successful disk check are not evidence of runtime invocation.
- Upstream 1.3.1 metadata was observed; no source commit, upstream byte hash or live-tested team baseline is fabricated. See VALIDATION.md.

## 2.0.0-rc.1 — 2026-10-09

Local-test candidate; not a published release. Live Claude Code/Codex behavior remains to be evaluated.

### Changed

- One shorter core workflow with conditional references; no mandatory external grilling or subagents.
- Discover facts independently, batch nonblocking questions, and interrupt only at a meaningful decision boundary.
- Persist approval revision/scope and delegate ordinary execution without repeated micro-approvals; scope expansions and reserved decisions still need the user.
- Create task records before substantial discovery or implementation. Add lightweight records, before/after checkpoints, ownership, worktree reconciliation and cold recovery.
- Audit the task-attributable final state without automatic staging. Preserve unrelated staged/unstaged edits; Git publication actions remain separately authorized.
- Classify regression, task-caused, baseline and environment failures; retain final-state verification after the last repair and honest partial reporting.
- Make abstraction/comment standards and directly superseded-code cleanup concrete, without banning helper names or deleting unrelated code.
- Retain optional reader-focused PDFs, with reuse of applicable owner-approved language and honest reviewer limitations.
- Align README, prompt examples, plugin descriptions and Codex metadata with these defaults.

### Added

- Standard-library structural validation, safe disposable fixtures and tooling tests; behavioral scenario guide for local baseline/candidate comparison.
- Candidate verification report and source/design notes. No automatic CI, service, installation, staging, commit, push or release action.

## 1.3.0 — 2026-09-24

The relay said what was done and what remained, but not what was learned, and nothing kept the project's own docs honest. Tests could pass beside an architecture doc that still described the old system.

### Added

- **Documentation is part of the implementation.** A change to architecture, ownership, dependencies, data flow, user flow, build flow, or runtime behaviour updates the project's existing docs in the same task, before its item is ticked. Stale text is corrected or deleted, not duplicated.
- **Recon finds the docs and the reach.** Two new recon questions: what the change touches beyond the edited files, and which docs describe the area today.
- **A task folder replaces the single task document**, and moves from `docs/superpowers/plans/` to `docs/plans/YYYY-MM-DD-<slug>/`. `PLAN.md`, `TODO.md`, `FINDINGS.md`, and `DECISIONS.md` (created on the first decision; ADRs in `docs/adr/` for hard-to-reverse architecture calls).
- **TODO states with proof.** `[ ]`, `[~]` (one per running lane: where the last agent stopped), and `[x]` only with its proof seen.
- **Maximum parallel delegation.** The orchestrator delegates every TODO item and fans out to the harness's concurrency limit. Items are grouped into lanes with non-overlapping files; lanes run at once, each as implementer → test writer, and the verifier runs once over the full diff when all lanes are done. Running subagents are never interrupted: cross-lane effects become findings and queued follow-ups.
- **A seventh audit check.** Docs that no longer match the code, and whether the diff delivers the goal in `PLAN.md`. The verifier checks docs too.

### Changed

- **SKILL.md is roughly half its old length.** Formats moved to `TASK-FOLDER.md`, the audit checks to `AUDIT.md` (now the single copy; `CHATGPT-PROMPTS.md` points to it). Tests folded into the implement step, so there are seven steps instead of eight.
- **An existing task folder is continued**, not duplicated. Recon looks for one before planning.

### Fixed

- **Parallel workflows no longer write to each other's task folders.** With several workflows running in one repo, the agent sometimes guessed which folder or changelog to update. It now claims one folder in batch 1 (`Task folder: <path>`) on evidence only: the user named it, or its `PLAN.md` goal is this exact work. Recency, a similar name, or an in-progress `[~]` item do not count. When unsure it asks. Other task folders are read-only, and shared files like `CHANGELOG.md` are written only when the plan names them.
- **Findings are written as they happen**, not at the end; audit findings go to `FINDINGS.md` and become `TODO.md` items.
- The `⚠️ untested` line moves from the changelog to `FINDINGS.md`.

## 1.2.0 — 2026-09-18

1.1.0 stopped the agent from implementing before its questions were answered, but let the questions leak out one at a time, mid-flight, while subagents were still reporting. And it asked them before reading any code, which made them unanswerable.

### Added

- **An investigation step.** The flow now reads the codebase before it plans: parallel recon subagents map what exists, every call site, what the tests cover, and what constrains the change. This step was in the original team flow document — *"bestaande implementaties en relevante code controleren"* — and was missing from 1.0.0 and 1.1.0. Its absence is why the plan's questions were uninformed.
- **Two batches, and nothing in between.** The user is interrupted exactly twice: once after investigation with the plan and every question, once at the end with the report and anything that came up. Each batch is one numbered message with a recommendation per item, and it ends the agent's turn.
- **A parallelism rule.** Subagents run in parallel when they only read or touch different files, sequentially when one needs another's output or they would write the same file. Recon fans out; implementer → test writer → verifier does not.

### Fixed

- **No question is asked while a subagent is running.** Every dispatched agent finishes first. A question arriving beside a half-finished recon report was the reported mess.
- **Questions found mid-work park instead of interrupting.** Work continues on everything that does not depend on the answer; the agent stops early only when nothing else can move.
- **The document choice and the go are one round.** They were two separate asks inside a single step, which cost two round-trips.
- **Test decisions park for batch 2** rather than firing their own interruption.

## 1.1.0 — 2026-09-18

The 1.0.0 skill would start implementing before its questions were answered. It no longer can.

### Added

- **Checkpoints.** Four moments now belong to the human, named in a table near the top and marked 🛑 at each site: the goal is settled, the plan is approved, the document is chosen, and a test decision is made. Each one ends the agent's turn. `Done when:` measures the agent's work; a checkpoint measures the user's answer, and only their words clear it.
- **A plan, and a go gate before any code.** The document's Open list is the plan. The agent drafts it, shows it, and stops. Nothing outside the document is written until the user says go.
- **Repo pinning.** The agent states which repository it is working in before anything else, and treats every other directory its session can reach as out of scope. Sessions configured with additional working directories were sending recon into unrelated products.

### Fixed

- **Grilling no longer runs half-way.** The interview must finish and be confirmed before implementation; its outcome then becomes the prepared prompt. The old "return here with what it settles" assumed a frame that was long gone by the time the interview ended.
- **Subagents are strictly sequential.** The previous "run independent ones together" could dispatch the implementer and test writer onto the same files at once.
- **The audit is scoped to this task.** It sees only the diff for the files this task changed, leaves anything already staged alone, and treats pre-existing code as out of scope unless asked.
- **The audit runs twice.** A fix made in response to a finding was the one change in the flow that nothing checked. Capped at a second pass.
- **A real finding promotes a trivial task out of trivial.** A second call site was never a one-file change; the task restarts properly with a document.
- **Writing a missing `AGENTS.md` is an offer, not a detour.** It was an unbounded side-quest the agent took alone.
- **Every subagent's inputs are specified.** Previously only the implementer's were.
- **The `⚠️ untested` line has somewhere to go on a trivial task** — the final report, since there is no document.

## 1.0.0 — 2026-09-18

First release.

### Added

- **`workflow` skill** — the team development flow, end to end:
  - Classifies incoming work into three doors: a prepared prompt, a bare goal (handed to `grill-me`), or a trivial change that skips the flow but still gets audited.
  - Reads the project's `AGENTS.md` / `CLAUDE.md` before touching anything, and writes one when neither exists.
  - Keeps a handover document at `docs/superpowers/plans/YYYY-MM-DD-<slug>.md` with open items and a changelog, updated during the work rather than at the end.
  - Runs every task through three subagents: implementer, test writer, verifier.
  - Never skips tests. When tests can't run, asks — and records a `⚠️ untested` line in the changelog when the answer is to proceed without them.
  - Audits the staged changes in a **fresh subagent** that sees only the diff and the repo, never the implementation conversation.
  - Stages and stops. Commits stay with the human.
- **`CHATGPT-PROMPTS.md`** — what to ask for when preparing a task prompt or an audit prompt outside the agent.
- **`agents/openai.yaml`** — display metadata for Codex.
- **Claude Code plugin manifests** — the repo installs either via `npx skills` or as a Claude Code plugin.

### Notes

The triviality bar is deliberately strict: one file, no logic or control-flow change, no new behaviour, no new dependency. Anything else takes the full flow.
