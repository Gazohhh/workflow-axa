# Auto-log task time and task status to Clockify and Salt

## Current checkpoint
- Updated / phase: 2026-12-21; specifying agreement 3 (full control from a session with no project; agreed 2026-12-21, D20; tickets and a new offer next); built work T1 to T10 stands: whole suite run, review S1 failed, repairs reviewed in S2 passed, S3 pending
- Playbook: feature plus Security plus Compatibility — a new capability that stores API keys, writes to billing records and task boards, and registers hooks other people's sessions run; scope: the task; classification question: not asked (the request states a feature)
- Agreement (gate one): agreed (agreement 1, then agreement 2 with the plan-review corrections, then agreement 3 for full control from a control session, 2026-12-21, owner answered Agree to agreement 3; D20)
- Offer: #3 approved (37469717e53a33c7), the same scope as #1 plus tests/test_ui_design.py and tests/test_owned_skills.py (D16); the hook reads the answer, not written here
- Implementation: in progress; T1 to T10 built; T1 to T9 automatically checked (V2 to V10), T10 documents written and docs_check 0 blocking, whole suite pending
- Verification / owner acceptance: not run
- Blockers: none; VALIDATION.md still says 27 skills until the owner writes it (red validator line, V7); T5 and T6 Human checks need the owner's keys
- Changed files: hooks/approval.py (2 data entries), hooks/hooks.json, hooks/tracker.py, hooks/tracker_lib/ (8 files), skills/workflow/scripts/settings.py, skills/workflow-specify/SKILL.md, tools/validate.py, tests/test_tracking_settings.py, tests/test_tracker_clockify.py, tests/test_tracker_process.py, tests/test_tracker_ask.py, tests/test_tracker_modes.py, tests/test_tracker_salt.py, tests/test_duplicate_skills_hook.py, tests/test_package_contract.py (T1 to T5); T6 to T10: hooks/tracker_lib/check.py, recap.py, salt.py, skills/track/ (SKILL.md, SETUP.md, RECAP.md, agents/openai.yaml), .claude-plugin/plugin.json, tests/test_tracker_check.py, test_tracker_match.py, test_tracker_reminder.py, test_tracker_report.py, tests/test_ui_design.py, README.md, UPGRADE.md, CHANGELOG.md, CONTEXT.md, docs/ARCHITECTURE.md, docs/RULE-CONTRACTS.md, tests/README.md
- Next safe action: when the owner asks to continue: run review S3 (fresh reviewer, snapshot S3 of the 32 unchanged files, see FINDINGS), then completion_check check, then write PLAN Outcome via workflow-deliver, then /code-review. Not written yet: Outcome, delivery report. Live checks need the owner's keys.

## Working context
- Owner: Ruben
- Repository: `C:\code\Skills\workflow-axa`. At the start the checkout was on `fix/theme-folder-templates-not-styling` with unrelated uncommitted edits; while this task ran, those edits were committed on that branch (`0d9fd23`), the checkout moved to `main` and fast-forwarded to release 2.22.0 (`5d8ce93`), and the tree is clean apart from this task folder. D1 (new branch in this checkout) therefore starts from a clean `main`. The branch is not created yet: creating it is a git write for the implementation phase.
- Task identity: new. No existing plan in `docs/plans/` mentions Clockify, Salt or time tracking (searched the repository for `clockify|salt.md|time tracking|timesheet`, no matches at the start).
- Rules readiness: `rules_stamp.py --maintenance` returned `review` (no stamp yet for `AGENTS.md` and `CLAUDE.md`). Opened `AGENTS.md`; its boundaries (hook changes tested in isolation, no commits without permission) are respected. No rule edit proposed. Receipt not recorded.
- Installed workflow-axa used for these instructions: 2.20.1 (plugin cache); the repository itself is now 2.22.0, whose release notes mention "scoped planning", "conditional clarification" and "scheduler recovery". Not read yet; the planning phase must check them against this task.
- Specialists: `grilling` (used, rounds 1 to 3), `blast-radius` (planned for the hook, settings and offer changes)

## Goal and acceptance
Goal (owner's words, 2026-12-21): "because we use the workflow axa skill for everything we do, it should have a pretty nice hook for automatically logging stuff to salt and or clockify". Both platforms are optional. Setup asks the user to connect one or both; with none connected nothing happens. A setting chooses between asking before writing and doing it at once, per service.

Acceptance: A1 to A12 in the agreement.

## Approach and scope
Starting material: the standalone plugin at `C:\code\Skills\clockify-axa` (Clockify hook with 33 passing tests, setup and clockify skills), ideas from `C:\code\Skills\focus-orchestrator` and the plan in `C:\code\Skills\orchestrate`, and `salt-attach.py` in `C:\code\Skills\workflow-paperclip-daily-checkin` for the Salt HTTPS call (E10). Design and tickets come in the planning phase.

## Agreement

Agreement 1, proposed 2026-12-21. Effort: Strict (stores keys, writes to people's billing records and task boards, registers hooks).

**In plain words.** workflow-axa gets an optional tracker. When you connect it, it records your time in Clockify and your task status on your Salt Tasks board, driven by the workflow tasks you already run. Nothing is connected by default, and with nothing connected the tracker does nothing and says nothing.

### Requirements

- R1 Clockify and Salt are separate and optional. Each one is connected on its own in a setup step. A service that is not connected is never contacted. (Source: owner, "optional" for both; setup asks to connect either.)
- R2 Setup connects a service, checks it with a read-only call, and asks for its two settings. For each service: "ask" or "auto" (default ask). For Clockify: how parallel runs are recorded (R7). It also builds the folder-to-Clockify-project map from the person's own Clockify projects. (Sources: owner; D2, D3.)
- R3 When a workflow task starts or continues, Clockify gets a timer on the project the task's repository folder maps to, described with the task's name. Salt gets the task's card set to In Progress, matching an existing card first (R9) and creating one only when none matches. (Source: owner, goal.)
- R4 When a task ends, Clockify's timer stops and the Salt card moves to Done on delivery. When the owner pauses or stops the task, the timer stops and the card stays In Progress. When the owner cancels it, the timer stops and the card is left as it is. (Source: workflow task phases; the cancel rule is an assumption, A10.)
- R5 Ask mode follows the plan approval (D5). In ask mode a service writes nothing until the owner approves the task's offer, and the offer names the tracking it will do, so the one answer to the one question covers it. Time worked before that answer (clarify, specify) is logged afterwards, starting at the task's first prompt. If the offer is rejected, or the task ends without an offer, nothing is written. Auto mode writes at the first prompt of the task. Each service has its own mode.
- R6 Sessions with no workflow task (explaining, researching, reviewing) are logged to Clockify by working folder in both modes. In ask mode the agent asks once, at the start of that session. Salt is not changed by such sessions. (D8.)
- R7 Several workflow runs at once: Salt keeps one card per task, all In Progress together, each moving to Done when its task is delivered. Clockify has one timer per person, so setup offers two modes. "Follow": the timer follows your latest prompt and switches task when you work in another session, never overlapping. "Single": one timer called "workflow" that lists the active task names. One entry per task, overlapping, is not offered. (D3.)
- R8 Salt is updated by the hook itself over HTTPS with a personal token and the Salt address, the way Clockify is, with no model call and no change to the approval hook. (D4.)
- R9 Before creating a Salt card, the tracker looks for an existing one on the person's Tasks board by task name and repository, and asks when the match is unclear. (D6, idea from the orchestrate plan.)
- R10 The Salt card and the Clockify description carry the task's "done when" line, taken from the task's agreed acceptance. (D6.)
- R11 When a session opens, the person sees their current tasks, how long each has run, and what Clockify is currently recording. (D6.)
- R12 A scheduled morning brief and end-of-day recap summarise Salt cards and Clockify hours. Registering any schedule needs the owner's Yes first. (D6.)
- R13 The tracker never blocks or slows a prompt: failures are logged to the workflow-axa hook log and the prompt goes on. It never stops, edits or restarts a timer it did not start, and it does not restart a timer you stopped by hand.
- R14 Secrets: the Clockify key, the Salt token and the Salt address come from environment variables. They are never written to a repository, a task record, the log or chat. Clockify descriptions hold the task name only, never prompt text.
- R15 Compatibility: the approval hook, offers, the CSS switch and every existing hook behave exactly as today. A machine with no tracker settings behaves as if the tracker did not exist, except that it never writes without asking.

### What stays the same

All existing workflow phases, offers, approvals, hooks, skills and settings. The standalone `clockify-axa` plugin is untouched; its tested logic is reused, not edited. No model call is needed for tracking.

### Not included

Overlapping per-task Clockify entries. Model-driven Salt updates. Changes to the approval hook's rules for Salt or Clockify. Other trackers (Trello, ClickUp, Jira). Billing rates and invoices. Editing or deleting entries the tracker did not create. A team dashboard.

### Acceptance (things someone can observe)

- A1 With neither service connected, a whole workflow task run produces no network call and no tracker output.
- A2 Clockify auto: the first prompt of a task starts a timer on the mapped project, described with the task name; the next prompt on the same project writes nothing.
- A3 Clockify ask: nothing is written before the offer is approved; after approval an entry exists that starts at the task's first prompt; rejecting the offer leaves Clockify untouched.
- A4 Salt auto and ask: the card shows In Progress (found or created), moves to Done on delivery, and stays In Progress when paused; in ask mode this only happens after approval.
- A5 Two tasks at once: "follow" gives one timer that switches with the latest prompt and never overlaps; "single" gives one "workflow" timer naming both; Salt shows two cards In Progress.
- A6 A session with no task asks once in ask mode, and logs by folder when answered yes; it changes nothing in Salt.
- A7 With Clockify or Salt unreachable, or a wrong key or token, the prompt is not delayed beyond the hook timeout, one line goes to the log, nothing is half-written, and no secret appears in any record, log or output.
- A8 A timer started by hand, or stopped by hand, is never stopped, edited or restarted by the tracker.
- A9 A missing or unreadable setting means ask for both services. Each service's mode changes independently, and changing it needs the owner's Yes, like the CSS switch.
- A10 Setup on a machine with one service connected leaves the other off, and its read-only check names any project or folder that does not match.
- A11 The existing hook tests, the repository's own checks and new tracker tests all pass, and the tracker is measured for request volume: a normal prompt makes at most one Clockify call, because Clockify answered "too many requests" during today's session.
- A12 Each borrowed piece (R9 to R12) can be left out without breaking the core (R1 to R8, R13 to R15).

### Assumptions the owner can reject

- A1 The two modes live in `~/.workflow-axa/settings.json` next to the CSS switch and change through `settings.py`, not through plugin `userConfig`.
- A2 The Clockify key is read from `CLOCKIFY_API_KEY`; the Salt address and token have their own environment variable names, chosen in planning.
- A3 Code goes under `hooks/` and `skills/`, with its own tests, registered in `hooks.json` and `plugin.json`.
- A4 The offer names the tracking in its existing `operations` list (E13); no new offer field.
- A5 A new Salt card has Status In Progress and `Added by` set to the person's name.
- A6 Clockify mode default is "follow".
- A7 Build order: core first (R1 to R8, R13 to R15), then R9 and R10, then R11, then R12. The owner can stop after any step.
- A8 Entry descriptions are the task name, with no model-written summary, so prompt text never reaches an invoice (this replaces the standalone tracker's Haiku description).
- A9 Time before the offer is approved is logged afterwards with a past start time (E14).
- A10 A cancelled task leaves its Salt card unchanged.

### Deferred, with who decides

- Nothing about the earlier unrelated edits remains open: they were committed on `fix/theme-folder-templates-not-styling` and the checkout is now clean on `main` (E9 update), so the new branch starts from a clean tree.
- The environment variable names for the Salt address and token, and whether the recap writes into the existing Daily log database: planning, then the owner.
- Whether Salt accepts the hook's HTTPS calls from every colleague's machine: checked during planning with a read-only call (E10 limit).

### Agreement 2 (proposed 2026-12-21, from the plan review; D11)

Corrections to agreement 1 found while writing the tickets and in the independent review (FINDINGS "Plan review"). Everything else in agreement 1 stands.

- R10 narrowed: the "done when" line goes on the Salt card only. Clockify entry descriptions stay the task name (R14), so no prompt or sensitive text can reach an invoice.
- R9 narrowed: an existing Salt card is reused only when its title equals the task's name. A near match is never taken and no question is asked; it is named in a note to the agent, which may tell you.
- A9 and R1 clarified: a service with no setting entry is not connected and nothing happens. A service whose mode value cannot be read means ask. Changing the tracking settings is owner-only: you run the printed commands yourself in a terminal; an agent's attempt is refused. (Not "a Yes like the CSS switch".) The sentence in R15 that a machine without settings "never writes without asking" is dropped; such a machine writes nothing at all.
- R15 clarified: the approval hook gains exactly two data entries and no new rule: one makes the new `settings.py tracking` commands owner-only; one adds the tracker's own state folder to the places only hooks may write. No existing rule of that hook changes.
- R4 made exact: the phase is read from the leading word of the checkpoint's phase line. `closed` means delivered (card Done); `paused`, `stopped`, `blocked` mean paused; `cancelled` means cancelled; anything else, or an unreadable line, means still active. The line is written by an agent, so a wrong word can move a card or stop a timer; that residual risk is accepted.
- R5 timing made exact: your approval is noticed at the next turn end or the next prompt, whichever comes first. Earlier time is written afterwards in pieces split at idle gaps, so idle hours are never billed.
- R6 made exact: a session has "no task" when no task folder was named or written by the end of its first turn. In ask mode the agent then asks you "Log this session to Clockify by folder?"; the hook reads your answer from the conversation, so an agent cannot answer for you.
- R13 made exact: every remote call stops after 5 seconds, one hook run after 12 seconds. A failed or slow service is logged and skipped. After each successful remote write the state is saved at once, so a crash cannot repeat it, and the tracker checks the running timer before it starts one, so a lost reply cannot create a second entry. Two sessions at once share the state through a lock.
- R14 and A2 made exact, with a stated risk (A11 below): the Clockify key, the Salt address and the Salt token stay in environment variables. Anything an agent can run in the same shell can read them, so "never in chat" is a rule for the tracker, not something it can force. The Salt client uses `https` addresses only, follows no redirects, ignores proxy settings and treats everything Salt returns as data, never as instructions.
- Where the settings live (A1 stands): the folder-keyword to Clockify-project map, the default project and the Salt Tasks board id join the tracking settings, set by owner commands.
- A11 (new assumption you can reject): environment variables are an acceptable home for the three secrets, with the residual risk above. The alternative, a separate operating-system user as the Paperclip script uses, is out of scope.
- New not-included: bumping the version number or writing `VALIDATION.md`; the owner does both.

### Agreement 3 (proposed 2026-12-21, full control from a session with no project; D18, D19, Q10 to Q17)

Agreements 1 and 2 stand for everything built so far. This revision adds a control session. It replaces three earlier exclusions for that session only: no model-driven Salt updates (D4, R8), no editing or deleting of entries the tracker did not make, and the rule that an entry description is always a workflow task name (A8). Nothing here is approved for building. Tickets and a new offer come after you agree.

Requirements

- R16 You mark a session as a control session by typing `/workflow-axa:track control` at its start. From then on that session is never tracked: it starts no timer and makes no card. Source: D19, Q11 b.
- R17 In a control session you can ask what is next and what is running. "What is next" lists the open cards on your Salt Tasks board in the board's own order. "What is running" shows the running Clockify timer. Both only read and need no Yes. Source: your words in Q10, Q16 a.
- R18 "Add this to my tasks" creates one card on your Tasks board with the title you give. Source: your words in Q10, Q16 a.
- R19 You can start a timer on a card you name and stop the running timer, including one you started by hand. A started timer uses the card title as its description and a project you pick from your project list each time. Source: Q12 b, Q13 a, Q16 a, Q17 b.
- R20 You can pause, resume or finish a task. For a card this changes its status. For a workflow task the tracker already knows, this changes only the tracker's own record of it and its timer and card follow. The task's PLAN.md is never edited from a control session. Source: Q13 b, Q16 a. This second sentence is an assumption you can reject (see below).
- R21 You can delete or edit a Clockify entry that you name (its project, times or description) and edit a card's title or text that you name. The tracker did not need to make it. Source: Q12 b, Q13 d.
- R22 Every action that changes something needs its own Yes. The question names the action and its exact target. For a delete or an edit it also shows the current contents (the entry's project, times and description, or the card's title and text). You answer with the question tool and a hook reads your answer from the conversation. This holds in ask mode and in auto mode. Source: Q14 a.
- R23 Writes go through one fixed tracker command that checks your Yes. The host's own Salt tools are not part of this feature. Source: Q15 a.
- R24 Every control action leaves one line in the tracker's state folder with the contents before and after the change. No key or token is written there. Source: agent proposal to make delete and edit traceable, an assumption you can reject.

What happens for each actor

- You, in a control session: you type the command, ask in plain words, and answer one question per change. A read gives its answer at once.
- The agent: it can run the fixed command to read. To write, it asks the question for that action. The command refuses to write unless your exact Yes for that exact target is in the conversation.
- The tracker hook: it leaves the control session alone. While a timer that you started from a control session runs, automatic tracking of workflow tasks leaves it alone, as it does for a timer you started by hand, and it resumes when that timer stops.

Failures

- No Yes, a No, or an answer to a different question: nothing changes and the command says why.
- Clockify or Salt is down or slow, or refuses the change (for example a locked entry): one clear message, nothing half-done, and no automatic retry of a control write.
- The target changed after you said Yes (its contents differ from what the question showed): the command refuses and asks again.
- The named card or entry does not exist, or two match: the command lists the matches and changes nothing.
- You forget to type the control command: the session is tracked like any session with no task. Typing it later stops tracking from then on. It does not delete what was already written.
- Text from Salt or Clockify (titles, descriptions) is cleaned before the agent sees it, and the agent cannot change the target between your Yes and the write.

What stays the same

Automatic tracking of workflow tasks, ask and auto mode, follow and single, the settings and who may change them, the session reminder and the recap, and the hook never blocking a session. Agreement 2's rule that a card is reused only on an exact title still holds for automatic cards.

Not included

Editing a task's PLAN.md from a control session, bulk changes (one target per Yes), billing rates and invoices, other trackers, the host's own Salt tools as a write channel, scheduled or unattended control actions, and any change to version numbers or `VALIDATION.md`.

Acceptance (things someone can observe)

- A13 After you type the control command, a prompt and a turn end in that session create no timer and no card. In a session without it, the same folder is tracked as before.
- A14 "What is next" and "what is running" print cards and the timer and change nothing.
- A15 Each change shows one question with the action, the exact target and, for delete and edit, the current contents. A No or no answer changes nothing.
- A16 After a Yes, the timer start or stop, the new card or the status change is visible in Clockify or Salt with the right project, title and description, and the command prints what it did.
- A17 A delete or edit changes exactly the named entry or card. If its contents differ from the question, it refuses.
- A18 Adding the same card twice with one Yes makes one card.
- A19 With no Yes, a Yes to another question, or text the agent wrote itself, every write is refused with a reason.
- A20 A failing service gives one message and no half change, and nothing is retried on its own.
- A21 Titles with quotes, line breaks or instructions are shown cleaned and cannot change the target.
- A22 Each control action has one line with its before and after contents, and no secret.
- A23 While a control timer runs, a workflow task's automatic tracking starts no second timer and resumes after it stops.

Assumptions you can reject

- A pause, resume or finish of a workflow task changes only the tracker's record (R20), not PLAN.md.
- Reading needs no Yes.
- A Yes covers one target and is used once.
- A new card gets the board's default status. This is unproven until a real Salt run.
- A delete in Clockify is permanent. The before-contents line (R24) lets you recreate it by hand.
- A started timer is recorded as the tracker's entry, stays until you stop it, and does not end with the control session.

Deferred, with who decides

- Where the Yes is checked, and whether the approval hook needs a change: `workflow-specify`, and you at the offer. Agreement 2's rule that the approval hook has exactly two data entries (R15) is not widened until then.
- The command names, the question wording and the log format: `workflow-specify`.
- How a new card's properties are filled: needs one real read of your Salt board schema, so it waits for the live check.

## Approval
Not requested.

## Outcome
Pending.
