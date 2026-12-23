# Workflow AXA — 2.23.0

Use Workflow AXA to investigate a problem, agree on a change and check the result. Start with one request. Workflow brings in specialists when their methods help.

[Install](#install-and-check) / [First request](#start-in-60-seconds) / [All 28 skills](skills/workflow/SKILLS.md) / [Recover work](#checking-hooks-and-recovering-interrupted-work) / [Upgrade](UPGRADE.md) / [Contribute](#checks-and-release-source-checkout)

## Choose a starting point

| Goal | Start here | What happens |
|---|---|---|
| Understand or change code | [Workflow](skills/workflow/SKILL.md) | Investigations stay read-only. Changes require an approved offer. |
| Improve a brief | [Reframe](skills/reframe/SKILL.md) or [Sharpen](skills/sharpen/SKILL.md) | Get clearer terms or an investigation plan in chat. |
| Confirm a live bug | [Reproduce Bug](skills/reproduce-bug/SKILL.md) | Use the project guide. [Verify App](skills/verify-app/SKILL.md) helps create or update one. |
| Review work | [Plan Review](skills/plan-review/SKILL.md) or [Code Review](skills/code-review/SKILL.md) | Inspect a proposal or a diff. |
| Continue a task | [Resume](skills/resume/SKILL.md) | Check status before continuing or handing off. |
| Check project instructions | [Rule Maker](skills/rule-maker/SKILL.md) | Audit rules, check an agreement or diagnose installation. Setup and update require separate approval. |

## Install and check

Use one complete release per host. Follow the [setup guide](skills/workflow/SETUP.md) and [upgrade steps](UPGRADE.md) before replacing anything.

| Host | How to start | What to verify |
|---|---|---|
| Claude Code | Load the plugin root and use `/workflow-axa:workflow`. | Check the active plugin path and hook registrations. |
| Codex | Expose the release's skill folders under `~/.agents/skills/` and select `$workflow`. | Keep the full package for Python helpers. Claude hooks do not enforce approvals here. |
| ChatGPT | Select an available skill in the conversation. | Check repository and tool access first. A local installation alone does not give a chat those capabilities. |

Open a fresh session and ask for a read-only explanation. Check which skill loaded. [Diagnose missing skills or hooks](skills/rule-maker/DIAGNOSE.md) before relying on enforcement.

```bash
python -X utf8 skills/rule-maker/scripts/audit_installation.py --check-global
python -X utf8 skills/rule-maker/scripts/activate_rules.py --check
```

These read-only checks do not repair settings. What these checks do not prove: [docs/EVALUATION.md](docs/EVALUATION.md). Existing correct references remain valid when the install path stays fixed. For missing references, use the activation helper's preview/apply procedure after reviewing it. These check commands install no hook, auto-updater or tool sandbox; the plugin's own hooks stay registered through `hooks/hooks.json`.

**Skill descriptions missing from the skill list.** Claude Code gives the skill list a total budget of about 1% of the context window. When many plugins are installed, it drops the descriptions of the least-used skills and shows only their names. A workflow-axa skill then still loads by name, but the agent may not pick it on its own. To fix this, raise `skillListingBudgetFraction` in your Claude Code settings, or use the `skillOverrides` setting with `"name-only"` for plugins you rarely use. Both are your own settings; this package does not change them.

## Start in 60 seconds

Try **Investigate why checkout feels slow. Explain what you find without editing files.** For implementation, ask Workflow to propose the fix and tests.

For a vague idea, try `$reframe $sharpen Let me rearrange my dashboard` in Codex. The two commands return one brief. Then start `$workflow` with that brief. Clarify checks whether a user moves one tile or a whole group and reuses settled answers.

1. Ask what you want built, investigated or reviewed. Existing task records are reused.
2. For a substantive change, confirm the **behavior agreement**: what works, fails and stays unchanged. For settled Fast or Standard work on one journey, the offer carries the agreement. Strict work needs separate agreement.
3. Read the **offer**: what changes, its paths and protected operations, what stays out and the checks. Answer the one question: *Show review.html first*, *Approve from this summary* or *Change something*. A lightweight edit's offer is one short message that asks only *Approve* or *Change something*. Click the answer, or type it after an offer shown as text. Only an approved offer lets application code change. The plan report, with current/proposed flows and real UI-kit references, is built when you ask for it.
4. Get a short result: implemented tickets, tests, review, remaining risks and anything requiring human acceptance.

Understand the system: [one-page architecture](docs/ARCHITECTURE.md). Test in new sessions: [fresh-run guide](docs/EVALUATION.md). Installation and migration: [UPGRADE.md](UPGRADE.md). Current proof and limits: [VALIDATION.md](VALIDATION.md).

## How work is reviewed

Fast changes get a focused check and a separate self-review. Standard work normally needs one implementation approval and one integrated review. Strict changes, including payments and permissions, also get independent review at risk boundaries. The agent groups product decisions and handles routine technical choices.

The offer includes foreseeable supporting files and [specific package commands](skills/workflow/WORKTREE-DEPENDENCIES.md). An approved install can survive an unrelated reply or a verified resume. Changing dependency inputs or switching projects invalidates reuse. A revised offer can show just the differences when the prior approval is verifiable. Use `record.py offer show <task-folder> <id>` to inspect the whole scope. [Offline comparisons](docs/EVALUATION.md) distinguish repeated prompts from new decisions.

Workflow startup [reviews changed project rules](skills/rule-maker/MAINTENANCE.md) and newer guidance. It groups proposed edits into one decision and remembers reviewed inputs locally. Existing project protections stay in force.

See [verification by impact](skills/workflow/VERIFICATION.md) for copy changes, payment rules, deterministic evidence reuse and release checks. Selection depends on the agent tracing the affected behavior and honoring project requirements.

## The four workflow phases

`/workflow` is now a small coordinator. It finds the task, checks rules readiness, reads the task's records and hands over to the phase skill those records call for. Each phase owns its procedure and entry conditions. Direct invocation must satisfy the same conditions.

| Phase skill | What it does | Ends with |
|---|---|---|
| `workflow-clarify` | Traces real journeys, callers, failure and compatibility paths in current code, then asks only the user decisions that remain open | **Agreement** on behavior, scope, exclusions, journeys, acceptance and assumptions (PLAN plus a chat summary) |
| `workflow-specify` | Cuts the agreement into vertical tickets with dependencies, ownership, acceptance and test seams | The **offer** and the one question; the owner's answer is the implementation approval |
| `workflow-execute` | Builds ready tickets, in parallel when their files don't overlap: test-first where agreed, focused checks, repairs and an integrated review on Standards and Spec, with extra milestones for Strict work | A ticket ledger with evidence, handed to delivery |
| `workflow-deliver` | Checks every requirement, required check, changed file and review against current evidence; routes defects back instead of fixing them | The delivery record and an honest final report: verified, partial, not verified or waived |

**The offer and the one question.** Agreement permits the offer, never code. Only the owner's answer to the one question approves an offer, and only an approved offer permits application code and tests. A later material change reopens only the affected agreement items or tickets; unrelated approved work continues. Tasks approved before the offer model keep that authority for their recorded scope when the owner listed them in the legacy inventory; nothing is re-asked or rewritten. A lightweight edit still gets the minimal offer; a small behavior or architecture change is not lightweight because few files change. Definitions: [VISUAL-REVIEW.md](skills/workflow/VISUAL-REVIEW.md).

A message that another agent sends through T3 Code never approves, narrows or stops an offer; only the owner's own messages do. An offer can list `run: <exact command>` for a project's own test runner that the approval hook would otherwise refuse in a repository with several worktrees.

A plan report that asks for approval says whether users see a change on screen. A visible change needs its screen diagram, where each proposed screen names the kit part or existing element it copies, so the owner sees the chosen component before approving.

A small addition to an approved offer is `record.py offer extend`: the revision lists only what changed first, then the whole offer, and still needs the owner's answer. When the approval hook refuses a command because a repository has several worktrees, it names them and says which are merged, which folders are missing, and which hold a linked folder (such as a `node_modules` junction), to be unlinked before removal.

## Package contents

Full replacement package: **28 skills** (15 workflow-axa skills plus 13 that began as copies of other MIT projects and are now maintained here; the list is in `.claude-plugin/plugin.json`; credits in [VENDORED-SKILLS.md](VENDORED-SKILLS.md)), shared version-aware rules, rules-readiness, proactive grilling, approved flowchart reports, recoverable records and the artifact policy.

See the [skill directory](skills/workflow/SKILLS.md) for examples, permissions and next steps. [Older command names](UPGRADE.md#older-command-names) are listed in the upgrade guide.

## Entry points

Use the directory for standalone commands. These Claude plugin examples cover common routes.

```text
/workflow-axa:workflow <goal>
/workflow-axa:reframe <idea>
/workflow-axa:sharpen <task>
/workflow-axa:workflow-clarify <task>
/workflow-axa:workflow-specify <task>
/workflow-axa:workflow-execute <task>
/workflow-axa:workflow-deliver <task>
/workflow-axa:rule-maker audit|check|setup|update
/workflow-axa:ui-design <UI task>
/workflow-axa:ui-design kit-audit|kit-setup|kit-check <area or catalogue>
/workflow-axa:rule-maker diagnose
/workflow-axa:resume status|continue|handoff <task>
/workflow-axa:interrogate <plan | diff>
/workflow-axa:no-comments <files | diff>
/workflow-axa:wait-what
/workflow-axa:spar <idea or decision> [quick|normal|thorough|N|until agreement <cap>] [<A> vs <B>] [keep a SPAR.md|conversation only]
/workflow-axa:plan-review <task>
/workflow-axa:codebase-map explain|current|proposed|compare <scope>
/workflow-axa:track setup|check|brief|recap
```

Plugin syntax is shown; standalone names depend on the host. The main sequence is **rules readiness → find/reuse task → clarify (inspect current code, grilling, agreement) → specify (tickets, test seams, the offer and the one question: implementation approval) → execute (tickets, reviews, integration) → deliver (evidence reconciliation and final report)**. Each phase skill refuses to start without its prerequisites and names the phase that must run first. Kit setup or rule setup does not approve application changes. Backend work does not require a kit.

## Optional time and task tracking

Off until you connect it. With nothing connected the tracker hook (`hooks/tracker.py`) does nothing and costs one short process per event.

- **Clockify** records your own working time: one entry per stretch of work on a task, split when you were idle for more than 20 minutes, never two overlapping entries for one person. Projects come from a folder-name map you set once; a folder with no match uses your default project.
- **Salt** keeps one card per workflow task on your Tasks board and moves its status with the task (In Progress while it is active, Done when delivered; a paused or cancelled task leaves its card as it is). The card gets the task's `Acceptance:` line once. The model never edits Salt on its own.
- **Modes.** `ask` writes only when the task's approved offer names `track clockify` or `track salt`, or, for a session with no task, when you answer the folder question. `auto` writes without asking. `follow` keeps one Clockify timer that switches to the task of your latest prompt; `single` keeps one timer named after every active task.
- **Secrets** live only in environment variables you set yourself: `CLOCKIFY_API_KEY`, `WORKFLOW_AXA_SALT_URL` (must be `https://`) and `WORKFLOW_AXA_SALT_TOKEN`. No file this package writes holds them and no command prints them.
- **Settings** are the `tracking` part of `~/.workflow-axa/settings.json`, changed only by `settings.py tracking …`, which the approval hook reserves for you to run in your own terminal.
- **Session reminder and recap.** A new session names your active tasks, the time worked on each and a running Clockify timer. `/workflow-axa:track` sets everything up with read-only checks, and can write a morning brief (yesterday's hours) or an end-of-day recap.

Setup, the checks it runs and the limits are in [skills/track/SETUP.md](skills/track/SETUP.md) and [skills/track/RECAP.md](skills/track/RECAP.md). A failed call to Clockify or Salt is logged in `~/.workflow-axa/hook.log`, retried after two minutes and never blocks your work. Tested only against fakes so far; no real Clockify or Salt call has been made by this package's tests.

## Checking hooks and recovering interrupted work

From the package root run `python -X utf8 -I skills/workflow/scripts/hook_health.py`. On Windows you can start the probe with `py` instead. Exit 0 confirms local prerequisites only. For warnings, compare the named event and matcher with the package, and check where the host resolves `python`. Running the probe with `py` does not change how hooks launch. Check the current host's hook listing or startup diagnostics for the loaded package and events. Without that evidence, registration is unverified. Registration alone cannot prove enforcement.

For interrupted parallel work, the coordinator finds the task folder under the project's plans and the offer number in its PLAN checkpoint. From the project root substitute the package path, task folder and numeric offer ID below.

```text
python -X utf8 -I <package>/skills/workflow/scripts/swarm.py <task-folder> <offer-id> status
python -X utf8 -I <package>/skills/workflow/scripts/swarm.py <task-folder> <offer-id> recover
```

Status lists reservations for the task. Recovery lists expired attempts for that offer and leaves them held. Match the attempt to the worker, inspect its scratch output and preserve partial edits even if the changed list is empty. Only after confirming the writer stopped and reconciling its output, replace `recover` with `release <attempt-id>` for that same offer. When unsure, keep the reservation.

## UI policy: the CSS switch, off by default; reuse existing classes

Each machine has one CSS switch in `~/.workflow-axa/settings.json`, and it starts off. While it is off, agents write no CSS, and the hook refuses a styling write. Only your Yes to the exact question turns it on (`python -X utf8 -I <workflow>/scripts/settings.py css on`); a project's DESIGN.md with `css: never` keeps it off there. Either way, agents reuse only classes and IDs that already exist in the design kit or the existing code, mirroring the class and tag of the element they imitate, and ask which element to mimic when nothing matches. The full rules, including the plain-HTML exception and ordinary prompts without /workflow, are in the shared [DESIGN.md](skills/rule-maker/rules/DESIGN.md).

**Every UI-visible change gets a screen diagram** in the plan report, whenever one is built: current and proposed screens with the interaction arrows, from real captures when they can be taken safely, otherwise a layout sketch labeled as a sketch. The report's own renderer is a narrow exception for report styling; it gives no permission to style the application.

## The project kit is real code, not another HTML mockup

[Live-kit guide](skills/ui-design/LIVE-KIT.md): use the project's existing framework components and adjacent examples. Generate its current catalog and technical references through existing tooling. Keep project instructions short: catalog location, owner and project constraints. Do not manually maintain several copies of a component/style inventory.

An optional **read-only local Storybook index inspector** reports selected example identities, missing sources and metadata changes. It does not install/run Storybook or discover every transitive import. [Kit workflow](skills/ui-design/KIT.md) supports audit/setup/check of existing sources. Actual Altinstar/Cheflabels kits are not supplied or invented by this package; connecting each real project's tooling is separately scoped work.

Human acceptance stays recorded once. Component edits can refresh current previews after rebuild; they do not renew approval or rewrite historical review captures. Deleted sources cause affected selection checks to fail, not a guessed replacement.

## Checks and release (source checkout)

The release ZIP holds what an installation needs: `.claude-plugin/`, the registered skills, `hooks/`, `LICENSE`, `docs/DESIGN.md`, `docs/ARCHITECTURE.md`, `docs/EVALUATION.md`, `README.md`, `CHANGELOG.md`, `UPGRADE.md`, `VALIDATION.md` and `VENDORED-SKILLS.md`. It leaves out `tests/`, `tools/`, task records (`docs/plans/`) and evaluation output, so run the checks from a clone of the repository:

```bash
python -X utf8 -I tools/quick_check.py          # validator + tests related to your changed files
python -X utf8 -I tools/run_shards.py           # the full suite in parallel (about 4 minutes)
python -X utf8 -m unittest discover -s tests -p "test_*.py"   # the full suite serially (over an hour)
python -X utf8 -I tools/validate.py
python -X utf8 -I tools/verification_summary.py --run --write VALIDATION.md
python -X utf8 -I tools/build_release.py
```

`quick_check.py` is not the full suite: it leaves out tests recorded as taking 60 seconds or more (`--all-tests` runs them) and any module that never names the changed file. `verification_summary.py --write` refuses a tree with uncommitted changes, because the record would name a commit that is not what was checked; commit first, or pass `--allow-dirty` and the record says so. An optional pre-commit hook runs `quick_check.py --staged`: `git config core.hooksPath tools/git-hooks`.

`validate.py` also fails when this README, the current CHANGELOG entry, UPGRADE or VENDORED-SKILLS state a skill count or a package or rules version that differs from the manifests. `verification_summary.py` rewrites only VALIDATION's current section; browser, visual and host checks stay NOT_RUN unless you pass their results. `build_release.py` writes the installable `workflow-axa-<version>.zip` with sorted entries, fixed timestamps and filename-based secret checks (not a content scan). The project's own code is MIT licensed ([LICENSE](LICENSE)); the formerly copied skills keep their own license files. Credits: [VENDORED-SKILLS.md](VENDORED-SKILLS.md).

[Upgrade guide](UPGRADE.md) · [Validation](VALIDATION.md) · [Central report contract](skills/codebase-map/TASK-REPORT.md) · [Strict reuse scenarios](tests/behavioral/STRICT-KIT.md) · [UI report contract](skills/codebase-map/UI-FLOW.md).

## Compatibility and limits

Tracking is optional and additive: with no `tracking` settings the package behaves as before. Its Clockify and Salt calls are unproven against the real services until the owner runs the live checks listed in the task record.

Non-UI report behavior is unchanged; `task_report` is optional and additive. Historical HTML and task files remain intact. Old UI draft/illustration inputs remain readable, but old permissive modes cannot generate a newly approval-ready application report; add real kit selections/capture provenance instead. JSON is optional as the authoritative kit format: existing Markdown catalogs can be projected inside the report input without another maintained file.

Original rc.6 HTML samples remain as **historical schematic demonstrations, not the current permission policy or project-kit evidence**. See their example README. No replacement styled application sample is manufactured in this release.

Test and validator results, with the commit and environment they ran on, are in the "Current verification" section of [VALIDATION.md](VALIDATION.md); older results there are history. What these results do not prove: [docs/EVALUATION.md](docs/EVALUATION.md). No application source, real kit, user profile, memory or project instructions were changed by creating this archive.
