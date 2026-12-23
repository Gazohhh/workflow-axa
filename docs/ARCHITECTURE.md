# Workflow AXA in one page

The purpose is to turn a software request into understood behavior, a visible plan, verified code, and a short handoff. `/workflow` is a **router**, not a second copy of every specialist. Use the smallest route that covers the risk.

## Selection and ownership

The router selects one playbook. Clarify asks consequential questions together. Specify binds stable requirement IDs and any worker cap to the offer. Execute computes eligible tickets, reserves exact resources, dispatches workers through the host and checks the integrated result. The coordinator alone writes shared records. Deliver reconciles evidence. Keep serial work available without delegation.

Blast Radius owns impact analysis for direct inspection, planning and diff review. Only explicit requests start Reframe, Sharpen, Retro or Formal Verify. The last of these has separate create, check and maintain modes. Verify App creates or maintains the project guide. Reproduce Bug uses it for a live symptom. [Choose a skill](../skills/workflow/SKILLS.md) by intent.

Clarify can use the terminology and measurement methods independently without starting their standalone commands. Reuse earlier decisions and bring only unresolved choices to Grilling. A nested consultation preserves the review boundary. A change request needs an explicit Workflow transition and the usual approval. Formal results never substitute for those journeys.

## What happens when you ask

| Your intent | What the agent does | What it must not do |
|---|---|---|
| Explain, investigate, review, audit | Read the relevant code and evidence; answer | Create task files, present an offer, change the application |
| Plan a change | Discover related task records, trace behavior, ask missing decisions, agree behavior, prepare the offer | Write application code or treat a suggestion as your approval |
| Change software | Follow the agreement, then present the offer and ask the one question; implement tested tickets after your answer approves it | Guess an irreversible choice, broaden scope, commit/publish unasked |
| Resume old work | Read current code and records; reconcile scope, offers, approvals, pending checks | Start a duplicate task, assume an offer is approved without your answer |
| Tiny exact edit | Present the minimal offer: its files, its check and a one-line why | Reclassify a visible behavior change as “tiny” to shrink the offer |

## One orchestrator, four owned phases

```mermaid
flowchart TD
    U["Request"] --> R{"Intent?"}
    R -->|"Inspect"| I["Read and report"]
    R -->|"Plan, change, resume"| C["Clarify behavior"]
    C --> A{"Agreement"}
    A -->|"Agreed"| S["Specify tickets and the offer"]
    A -->|"Open choice"| C
    S --> P{"Offer + one question"}
    P -->|"Approve"| X["Execute and test"]
    P -->|"Show review.html first"| H["Plan report"]
    H --> P
    P -->|"Change something"| S
    X --> D["Deliver with evidence"]
```

- `workflow` owns **routing** and applies the shared policies. It must not paraphrase the full other skills into its own SKILL.md.
- `workflow-clarify` owns **questions and behavior agreement**. It reads current callers and failure journeys first. `grilling` identifies consequential decisions and tests the agreement against awkward cases; it is allowed to ask *zero* questions when evidence and user words settle them.
- `workflow-specify` owns **tickets, checks, the offer and the one question**, and the plan report when the owner asks for it. Keep one-ticket work to one ticket when that is enough. A multi-layer user journey may need a vertical ticket; do not create bookkeeping tickets only to satisfy a template.
- `workflow-execute` owns **application edits, TDD and code review**. Run the checks that match the change, repair after feedback, and rerun affected checks after the final edit. The TDD loop includes refactoring after green when it is worthwhile.
- `workflow-deliver` owns **evidence and handoff**. “Implemented,” “tested,” “reviewed,” and “human accepted” are different facts. Report blocked or unverified work honestly.

The source-of-truth is the existing task folder: `PLAN.md` (scope/authority), `TODO.md` (tickets), `FINDINGS.md` (evidence), and `DECISIONS.md` (choices/reasons). The HTML/JSON report is a **dated snapshot**, not a live database or an approval button. A later status belongs in those records, not edits to a previously shown report.

## Which specialist is used?

| Need | Owner | When to load it |
|---|---|---|
| Code flow or report | `codebase-map` | Diagram requests, plan and delivery reports |
| UI selection / component reuse | `ui-design` | Application screen changes: reuse the existing kit first; with the CSS switch on and the project's DESIGN.md allowing it, styling within the approved offer; otherwise ask which existing element to mimic |
| Undecided behavior | `grilling` through `workflow-clarify` | After reading existing code and known decisions |
| A decision worth a cross-model debate | `spar` (user-invoked) | Only when the owner types `/spar`: two fresh models debate the WHAT and WHY with the owner as the third participant; the result becomes the agreement's Approach, and `workflow-specify` keeps the HOW |
| Architecture owner/interface | `codebase-design` / `domain-modeling` | A seam, responsibility or term is genuinely disputed |
| Build tests | `tdd` | An approved ticket has testable behavior |
| Verify code and standards | `code-review` | A changed diff, not another identical review |
| Does the output answer its reader's questions? | `skills/workflow/AUDIT.md` "Output read" | Before the plan or code review of something a person reads |
| Rules and host readiness | `rule-maker` (audit, diagnose) | Missing or changed rules, installation and duplicate-copy diagnosis |
| Status after interruption | `resume` (status, continue, handoff) | Existing work, never an invented clean slate |

The bundled specialists are skills of this package and live with the plugin. Optional external specialists are named in `skills/workflow/SPECIALISTS.md`; they are checked only when a step needs one and may block only that step. No skill may grant tool/file permissions by describing them.

## Keep it proportional

1. **Inspect without paperwork.** A “why does this fail?” question is not an implementation order. A later “fix it” enters the approval route.
2. **Ask only impactful unknowns.** First settle facts with code, tests and docs. For material choices, show options, a recommendation and consequences; save the question before sending it. Do not grill for aesthetic preferences when no UI is changing.
3. **Approve what can be seen.** Agreement confirms behavior; the owner's answer to the one question approves the offer: its behavior summary, paths, protected operations, exclusions and checks. Settled ordinary work on one journey carries its agreement in one offer, including related tests and documentation. VISUAL-REVIEW.md selects Fast, Standard or Strict by risk. The integrated review covers every ticket. Do not require a new approval for an in-scope test rerun.
4. **Show real visuals.** When the owner asks for the plan report, it shows current/proposed flows and error branches. For visible UI changes, select actual components/variants from the project's live kit and show a screen flow. The report renderer's own HTML/CSS is *only* for reporting; it does not give permission to design application CSS.
5. **Check on the right surface.** Unit and integration tests for functional behavior; device/browser or human verification only when the acceptance condition needs it. A failing pre-existing baseline must be separated from a new regression.
6. **Resume without asking twice.** Preserve approvals for the exact unchanged scope and detect partial code/test work. A provisional identity checkpoint exists because the team once lost that question across sessions; it is not permission to implement.

## Reduce copied report content

The installable package includes `skills/codebase-map/scripts/record_projection.py`: optional `heading:` and `ticket:` locators can freeze existing Markdown prose into a **new draft** JSON, then `--check` verifies that the draft still matches the source. Other report fields, diagrams and approval state remain authored/reviewed. See [TASK-REPORT.md](../skills/codebase-map/TASK-REPORT.md).

## What enforces the contract?

The local hook health probe checks package declarations and the launcher. Session registration and observed enforcement need separate evidence. Recovery reports expired reservations without releasing them. Only the coordinator reconciles and releases an attempt.

Claude Code runs the hooks registered in `hooks/hooks.json`, with known gaps for indirect shell/MCP writes:

| Event | Hook | What it does |
|---|---|---|
| PreToolUse (writes, Bash, PowerShell, Skill, MCP write tools) | `approval.py` | Allows a project write only inside an approved offer's paths and named operations; reads the owner's answer from the conversation; refuses styling while the CSS switch is off; keeps offer records, the switch and the legacy inventory out of direct writes; refuses `git clean`, bulk deletes of `.artifacts` and unrequested installs. A task in the legacy inventory goes through `phase_gate.py`'s Approval-line check. |
| PostToolUse, UserPromptSubmit | `phase_gate.py` | The legacy checker; these two hooks keep its fingerprints for legacy tasks. |
| SessionStart | `duplicate_skills.py` | Names second copies of workflow-axa skills and explains how to settle them; never blocks. |
| UserPromptSubmit, Stop, SessionStart, SessionEnd | `tracker.py` | Optional time and task tracking, off until Clockify or Salt is connected: records the person's work time in Clockify and the status of each task's card in Salt, and adds a short reminder at session start. Never blocks work; its one `block` is the Stop note that asks the folder question in ask mode. It does not write the project. |

Each hook call starts a Python process, so the hooks keep cheap calls cheap (task docs/plans/2026-11-19-workflow-speed):

- Read-only fast path. Before `approval.py` loads its parser (`hooks/lib/`), it allows a Bash or PowerShell call whose command provably writes nothing: one program from a fixed list (`ls`, `cat`, `grep`, `rg`, `find` without `-exec` or `-delete`, `Get-Content` and similar) or a read-only Git command (`status`, `log`, `diff`, `show`, a branch listing). A command with a redirect, pipe, `;`, `&`, `$` or a name such as `record.py` or `install` takes the full check. So does a call whose transcript exists but cannot be opened.
- The conversation only when needed. In the full check, the transcript is read only when the call writes something, derives a child offer, changes the CSS switch or changes the worktrees. A call that writes nothing never parses it.
- Cached parse. `read_events` keeps the parsed transcript lines in the hook cache (`WORKFLOW_AXA_GATE_CACHE`, default the system temp folder) with the byte offset it reached. The next call parses only the lines added after that offset. A transcript whose start or last parsed bytes changed is parsed again from the start. The cache holds only what came from the transcript: the offers each presentation names are checked against the offer files at every call.
- After-call early exit. `phase_gate.py` reads the event first and exits before its heavy imports when the event can produce no output. It still runs for every owner prompt (UserPromptSubmit), every AskUserQuestion answer, every `.html` path or command and every Edit, Write or MultiEdit of a non-Markdown file. Read stays in the PostToolUse matcher: a Read of a report records the report fingerprint that a legacy task's Approval-line check needs (FINDINGS E7), and `test_package_contract.py` pins the matcher.

`tools/measure_speed.py` measures these costs: words read on each path, hook process time on transcripts of several lengths, and owner stops.

`hooks/lib/` is the hooks' shared library, not a hook (2.16): `shell.py` (one tokenizer giving typed segments, and the shell-write parser), `commands.py` (the one command table, pure data, so the fast path can import it), `paths.py`, `transcript.py` and `session.py` (transcript reading and the session scan), `state.py` (the signed cache and the log), `checks.py` (the kept safeguards and read checks) and `types.py`. `approval.py`, `phase_gate.py` and `read_evidence.py` import it as `lib`; `approval.py` loads nothing from `phase_gate.py`. `hooks/read_evidence.py` is a library for the required-read check, not a hook. The tracker is the only Stop hook (below); delivery runs `skills/workflow-deliver/scripts/completion_check.py`, which needs a review of the exact bytes of every changed path before Done. The router picks a playbook from `skills/workflow/flows/`, and `skills/workflow/FALLBACKS.md` names what to do when a tool or check is missing. [RULE-CONTRACTS.md](RULE-CONTRACTS.md) lists what checks each hard rule and the remaining hook candidates. Codex currently relies on its host permissions and the instructions; this repo has no equivalent Codex hook. Keep application Git permissions, CI, code review and human approval in the engineering process; don't claim an instruction is a security sandbox.

`hooks/tracker.py` with `hooks/tracker_lib/` is the optional tracker (task docs/plans/2026-12-21-auto-time-and-task-logging); `tracker_lib` uses only the standard library and borrows from `hooks/lib/` just the path and transcript readers and the hook log. `config.py` reads the `tracking` settings through `skills/workflow/scripts/settings.py` and the three environment variables. `engine.py` is the one decision point: it turns each hook event into per-session and per-task activity pieces (split at 20 minutes idle; a 5 minute grace, a 2 minute backoff after a failed call) and calls two small ports, `Api` (`clockify.py`) and `Cards` (`salt.py`), which share one 12 second budget and follow no redirects. `state.py` keeps the state folder `<axa_home>/tracker/` under a lock; the approval hook protects it from agent writes. `tasks.py` and `approval_link.py` only read the task records and the approval transcript. `check.py` and `recap.py` are the read-only commands behind `/workflow-axa:track`. A crash in any of it is one `tracker-crashed` log line and exit 0, so a tracker fault never stops a session.

`tools/validate.py` keeps the package's own text and code in step, not a session: this file and RULE-CONTRACTS.md cite code by file and name (`hooks/lib/session.py` `scan()`), never by line number, and each name must exist; each CONTEXT.md owner row's key phrase appears only in its owner file; no owner points into `docs/plans/` or `docs/archive/`; backticked paths in skills and current docs exist; archived skills carry their banner and `disable-model-invocation`; hooks import only the standard library and their siblings, nothing loads a file from `tests/`, and each file load that crosses a folder is listed with its reason in `CROSS_LOADS`. Tests: `tests/test_static_checks.py`.

For release quality, see [EVALUATION.md](EVALUATION.md). For a quick start, see the repository [README](../README.md); long upgrade history lives in CHANGELOG and UPGRADE.
