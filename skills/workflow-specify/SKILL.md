---
name: workflow-specify
description: "Turn agreed behavior into scoped tickets, dependencies, checks and the offer for implementation approval; the plan report only when asked. Use after agreement or for a scoped revision."
---

# Workflow specify

Turn the agreement into tickets another agent could build, and get the offer approved. The plan report is built only on *Show review.html first* or when the owner asks. No application code or tests.

Read shared policies from sibling `../workflow/`: RULES.md, TASK-FOLDER.md, VISUAL-REVIEW.md and WRITING.md before step 1; any other file there only when a step below or its "Always" list names your case. Stop if missing; never substitute another installed copy.

**Before you start**, check: rules cover this scope (`workflow/RULES.md`); the checkpoint `Agreement` is agreed, legacy, waived or `not required` (`workflow/VISUAL-REVIEW.md` "No separate agreement"), otherwise go to `workflow-clarify`; no open choice blocks the plan; application UI has its `ui-design` mode and sources recorded (an unrecorded mode blocks only UI tickets) and `../ui-design/SKILL.md` read this session. When existing styles cannot produce the agreed layout, ask DESIGN.md rule 4's question; include new CSS only when the machine CSS switch is on (`rule-maker/rules/DESIGN.md` rule 1). Refresh evidence for files changed since the agreement.

## 1. Place the behavior

Put each behavior in the code that already owns it. Read `../codebase-design/SKILL.md` when an interface or seam is in question, `../domain-modeling/SKILL.md` when a term or owner is unclear. Every new helper, wrapper, fallback or setting must pass the necessity check in `workflow/AUDIT.md`. Pick risk guidance from rule-maker's ENGINEERING.md.

## 2. Cut vertical tickets

A **ticket** delivers one visible slice of a journey through every layer it needs, so it can be tested and reviewed alone. A ticket with no behavior of its own is a labeled prerequisite that names what it enables.

Cut to the work's size. A lightweight edit gets no ticket: step 5's **minimal offer** names its files, its check and a one-line why that names what outside the diff reads what changes, or "nothing". One-ticket work, a small visible change included, gets one ticket and the **one-ticket offer**. A ticket list is for multi-ticket work only.

Write TODO in the `workflow/TASK-FOLDER.md` format via `record.py`. Each ticket also states:

- **Scope**: files or areas it may change, and those it must not; **Cleanup**: code it replaces and removes.
- **Test seam**: the public interface the test uses, what it catches, what it misses and how that gap is covered; **TDD**: yes, or no with the reason.
- **How to verify**: the exact check and its output folder (`workflow/ARTIFACTS.md`); steps only a person can do marked `Human check: what, when` (or `needs human`), asked for together.
- **Documents**: the related documents it updates for what it builds, or none (`../rule-maker/DOCS.md`). Check documents against the built code with the final ticket.
- **Rules**: the project rules (each AGENTS.md or CLAUDE.md on the ticket's path) the change must follow, under References. A neighbor's pattern a rule forbids is no precedent: ask in step 5.

Done when the graph has no cycles, every requirement and acceptance item has a ticket and each ticket traces back to one, and parallel tickets share no file.

## Batch scope and worker limits

Group compatible tickets in one offer. Keep `behaviour` a stable, accurate goal. Put each independently editable outcome in `requirements`, for example `{"R1":"The checkout button reads Review order","R2":"Click opens the order summary"}`. Keep IDs stable across revisions. Preserve all unchanged values. Use the generated comparison, including removals and changed permissions. Never paraphrase it. A draft correction grants nothing.

For automatic scheduling name exact delegated paths and operations, include `.artifacts/workflow-axa/` in coordinator paths and show `worker_cap` of 1 or 2. Follow the labelled ticket fields in `../workflow-execute/SKILL.md` under Swarm execution. Keep shared writes serial. Omit the cap when automatic scheduling is out of scope. An extension retains the map and cap. Supply both again on a replacement when retained. Old offers without a cap never start workers automatically.

## 3. Name the bigger checks

Before naming checks in any offer, apply impact selection in `../workflow/VERIFICATION.md`. Separate the focused development checks from release-only requirements. Include the reason for an expensive suite and its estimated time. Keep a plain copy edit on the minimal route when eligible.

List checks for each group of dependent tickets and whole-feature checks against the agreement: other callers, compatibility, failure journeys, and each safety assumption from clarify as the check that could falsify it. Say what can't be checked and why. Without a test runner, a headless Edge or Chrome probe page can click (`--dump-dom`). Name what each check needs (server, port, device, account) and ask for it in step 5, so a needed check is never dropped silently at delivery.

## 4. Challenge it (when large or risky)

Run `plan-review` in a fresh context and resolve its findings. A behavior question goes back to `workflow-clarify`. Any answer that changes what users see or an agreed requirement (placement, wording, which rows) changes the agreement: write a new agreement revision for those items and ask for it in step 5's message; never record it only as a decision.

## 5. Implementation approval

Before presenting, match each ticket and its checks to the exact allowed paths and operations. Include directly affected tests in the initial scope. For example, pair `src/a.ts` with `src/a.test.ts` when the test needs editing. Resolve missing coverage together before asking. Adjacency alone grants nothing.

Trace likely supporting changes before asking. List the relevant tests, fixtures, docs, translations, types and direct callers as exact paths or narrowly bounded feature directories. Prefer exact paths in shared areas. Never request a whole repository, include a protected neighbor or broaden a child grant for convenience. For missing packages read `../workflow/WORKTREE-DEPENDENCIES.md` and include the exact operations up front. One offer can cover all tickets within this outcome.

First compare every ticket with the agreement line by line (behavior, timing, data, failures, assumptions); any difference is an agreement change (step 4). Then write the **offer** (the minimal offer for a lightweight edit, one ticket's paths for one-ticket work): a JSON file with the behaviour summary, the paths the tickets may change, the operations (only protected actions, each by its exact name: `git commit` when asked, `git push`, an MCP tool's name; never a check, except `run: <exact command>` for a project's own test runner that the hook refuses as writing to a place known only at run time; when `settings.py show` lists a tracking service in ask mode, add `track clockify` or `track salt` for it, because the tracker writes time and cards only under an approved offer that names them), exclusions, conditions and required checks; a lightweight edit's offer also sets `"lightweight": true`. For application UI, the behaviour summary names each new or changed screen part's kit item (id, source, variant) or the existing element it copies; the plan report refuses a visible change without its screen diagram and, in `reuse` mode, without those elements. Run the Unslop check of `../workflow/WRITING.md` on its prose and check its sources (`../workflow/WRITING.md` "Cited sources"), then create it with `python -X utf8 -I <workflow>/scripts/record.py offer create <task-folder> <file.json>`. Only the offer as `record.py offer present` prints it, in your reply or as a question's own text, counts as presented: copy that output unchanged, never rewritten, shortened, translated or escaped.

Present it with **the one question**. A lightweight offer's question has two answers, *Approve* and *Change something*, and no report option. Any other offer's has three: *Show review.html first*, *Approve from this summary*, *Change something*; when the change touches saved data, auth, a public interface, a migration, deletion, money, more than one owner or visible UI, recommend the report and say why.

- **With the question tool** (buttons), the default whenever the host offers one (Claude Code does): the question's text is the output of `record.py offer present <task-folder> <id> --question`, unchanged (the CSS line first, as printed), with exactly the answers above. Its footer line ends the question's text; a summary of your own goes in an earlier message. A recommended answer comes first, ends in "(Recommended)" and carries the reason as its description; you may put "**I recommend the report first**, because [reason]." and a blank line before the CSS line.
- **Only without a question tool**: the output of `record.py offer present <task-folder> <id>` is **the end of your reply**, as ordinary text with no code block or quote around it. Text before it ends with a blank line and has no `<`, no `$$` and no fenced block; put examples or HTML in an earlier message. Print the form without `--question` here; the owner types an answer's label or approve.

A host message tool (such as `send_to_user`) is not a presentation: the offer counts only as your reply's own text or as the question's text. A plain question such as "Commit and push?" approves no protected action; the action must be in an offer presented this way. `/approve <N>` counts only as a whole message.

**STOP.** Say "implements the behavior we agreed" only when the comparison found no difference.

Done when the offer was presented and the one question asked (one-line changes included). Record the owner's choice with `record.py offer presentation <task-folder> <id> html-first|chat`. On *Show review.html first* or the owner's request, build the report as `workflow/VISUAL-REVIEW.md` "Prepare the report" says (read `../codebase-map/TASK-REPORT.md`, `../codebase-map/FLOWCHART-DESIGN.md` and `../workflow/WRITING.md` whole first), name its `docs/plans/<task>/reviews/<file>.html` path, and ask again with *Approve from this summary* and *Change something*. Set `task_report.screen_change`; a change a user can see on screen (`visible`) also needs the report's screen diagram, kit screens with a design kit: VISUAL-REVIEW.md "UI work" owns its rules (read `../codebase-map/UI-FLOW.md` whole first); then preview is `not-needed`.

The hook reads the answer from the conversation; never write an approval yourself. Record `- Offer: #<id>` in the checkpoint and the answer in DECISIONS. This step owns qualified answers and corrections. A qualified answer ("yes, but not the database") approves nothing: write the narrowed offer with `record.py offer revise` (it marks the old offer superseded), present it, and ask once more. A correction of behavior or scope goes to `workflow-clarify` for those items; tickets, seams or presentation stay here. `/wait-what` is no answer: explain, then present the unchanged offer and the same question again.

## Revisions

Check coverage first. Log a newly discovered in-scope file at the next checkpoint. Continue when the approved paths and purpose already cover it. A directory grant never permits a new purpose. For an extension, include related uncovered files together. For a short revision verify the earlier decision before presenting it. If that evidence is unavailable, use `record.py offer present <task-folder> <id> --full` on the draft. If a previously approved revision loses its evidence, revoke that revision and create a fresh full offer for the same scope. The complete record remains available through `offer show`.

Rewrite only affected tickets and checks and show the difference from the last approved revision; other approved tickets keep running only under independently valid authority. A superseded offer stops covering every ticket it named, and reordering inside an approved offer needs no revision. Any change to the offer's allowed paths, operations or checks needs a revised offer and a new answer: `record.py offer extend <task-folder> <id> <additions.json>` when it only adds (`{"behaviour": "<what the addition does>", "paths": [...]}`, or any other list), else `record.py offer revise`, which keeps the earlier delegable paths and operations unless you give those keys. The new offer's presentation opens with what changed since the earlier one; present it and ask the one question again.

## Next

- Offer approved, or for a legacy task its recorded approval, with implementation requested: `workflow-execute`.
- Plan-only request: stop with the plan, approved or not.
- Blocked: record what blocks which tickets and what can still be approved.

Never open tracker issues.
