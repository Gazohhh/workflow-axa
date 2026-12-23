# Tickets

Revision 2 (2026-12-21), after an independent plan review (FINDINGS "Plan review"). Build order follows the agreement: core first (T1 to T6), then card matching (T7), the session reminder (T8), the recap (T9), then documents and the whole-suite check (T10). The owner can stop after any ticket. Shared files (`hooks/tracker.py`, `hooks/tracker_lib/`) are written one ticket at a time, so no two tickets run in parallel.

Rules for every ticket:
- Hook code is tested the way the host starts it: a subprocess test runs the exact `hooks.json` command (`python -X utf8 -I`, JSON on stdin, `WORKFLOW_AXA_HOME` pointing at a temporary folder) as well as calling the engine directly. Work stays in the repository on the new branch; nothing is installed into a live session, which is a Human check at the end.
- Standard library only, typed so `mypy hooks` passes, Python 3.10 syntax.
- Every remote call has a 5 second limit; one hook run stays under 12 seconds in total (the hook limit is 15). After a successful remote write the state is saved at once, so a crash never repeats a write. State changes hold a per-folder lock (`task_lock.py` style) so two sessions cannot corrupt it.
- Every new test file is listed in the ticket that adds it. Checks marked "needs the pinned tools" need ruff 0.8.4 and mypy 1.13.0 installed, which needs the owner's permission; until then they are recorded UNTESTED.

## Overview

| Ticket | What needs to happen | Status | Dependencies |
|---|---|---|---|
| R1,R2,R15/T1 | Per-service tracking settings, owner-only to change, state folder protected | Implemented — verification pending | none |
| R3,R4,R13,R14/T2 | Tracker hook with Clockify auto mode and the "follow" timer | Implemented — verification pending | T1 |
| R5/T3 | Ask mode: writes wait for the plan approval, offer names the tracking | Implemented — verification pending | T2 |
| R6,R7/T4 | Clockify "single" mode and sessions with no task | Implemented — verification pending | T2, T3 |
| R3,R4,R8/T5 | Salt over HTTPS: card In Progress, Done, paused | Implemented — verification pending | T2, T3 |
| R2/T6 | Setup skill, the read-only check and the package registration | Implemented — verification pending | T1, T5 |
| R9,R10/T7 | Reuse an exact-title Salt card, "done when" on the card | Implemented — verification pending | T5 |
| R11/T8 | Session-start reminder | Implemented — verification pending | T2 |
| R12/T9 | Morning brief and end-of-day recap | Implemented — verification pending | T5 |
| all/T10 | Documents, package contract, whole-suite check | Implemented — verification pending | T1 to T9 |

## Tickets

### R1,R2,R15/T1 — Per-service tracking settings, owner-only to change
Status: Implemented — verification pending

What needs to happen: the machine settings file gains a `tracking` part read by a new, separate reader (the existing `settings.read()` keeps returning only the CSS value). It holds, per service, whether it is connected and its mode (`ask` or `auto`), the Clockify parallel mode (`follow` or `single`), the folder-keyword to Clockify-project map with a default project, and the Salt Tasks board id. A service with no entry is not connected. An entry whose mode cannot be read means `ask`. Only the owner changes it, and the tracker's own state folder is closed to agent writes.

What should work:
- `settings.py show` prints the tracking part. Owner commands: `settings.py tracking clockify ask|auto|off`, `tracking salt ask|auto|off`, `tracking parallel follow|single`, `tracking map <keyword> <project>`, `tracking default <project>`, `tracking board <salt page id>`.
- A file with no `tracking` part, or a damaged one, behaves as "nothing connected" and never raises. The CSS switch and spar depth keep their values when tracking changes.
- In a workflow session an agent running any `settings.py tracking` command, with quoting or option variations, is refused with the owner-only message; the same command typed by the owner outside a workflow session works.
- An agent write into `~/.workflow-axa/tracker/` is refused ("only the hooks write there").

Technical details:
- May change: `skills/workflow/scripts/settings.py`; `hooks/approval.py` (two data entries only: one in `OWNER_RUNS`, one in `protected_places()`; no other line); `tools/validate.py` (allowed cross-folder load for the new reader, if the tracker loads it); `tests/test_tracking_settings.py` (new); `tests/test_settings.py` only if it pins the file layout.
- Must not change: what `settings.read()` returns, or how the CSS switch is asked, consumed or protected.
- Test seam: the reader and the CLI for values; for the refusals, the hook's own entry (`problem_for` or `main` with an active session fixture), not `owner_run()` alone, including the quoted and `--file` variants. Misses a live host refusal (Human check).
- TDD: yes.

Documents: `README.md` settings section (T10).

How to verify:
- `python -X utf8 -m unittest tests.test_tracking_settings tests.test_settings tests.test_approval_hook`; expected: all pass.
- `python -X utf8 tools/validate.py`; expected: no new findings.
- Human check: in a real workflow session the agent's `settings.py tracking clockify auto` is refused.

Verification: passed for the automated checks (V2); the Human check is not run

References:
- Supports: R1, R2, R15, A1, A9
- Depends on: none
- Evidence: V2, E24

### R3,R4,R13,R14/T2 — Tracker hook with Clockify auto mode and the "follow" timer
Status: Implemented — verification pending

What needs to happen: a new hook script reads each hook event, finds the current workflow task and its phase, and in auto mode keeps one Clockify timer on the task's project, described with the task name. It ports the rules of the standalone tracker: one call per prompt, only ever stop or edit its own entry, never restart one stopped by hand, an idle gap closes the entry at last activity plus grace. It also stores, per task, the times of the owner's prompts, so later tickets can show elapsed time and fill earlier time without counting idle hours.

Phase mapping (from the checkpoint's "Updated / phase" line, leading word only): `closed` means delivered; `paused`, `stopped`, `blocked` mean paused; `cancelled` means cancelled; anything else, or a line that cannot be read, means still active. The hook event at the end of a turn is called "turn end" in all text, to keep it apart from the owner stopping a task.

What should work:
- With no connected service the script exits at once, with no network call and no output.
- First prompt on a task starts a timer on the project the working folder maps to; a second prompt on the same task writes nothing; switching to another task stops the first entry and starts the next.
- Delivered, paused, stopped and cancelled end the entry.
- A Clockify failure, a timeout or a hanging server writes one line to the hook log and never blocks the prompt beyond the time limit; the key never appears in any output, log or state file.
- Entry description is the task name only. A lost reply never produces a second entry (the tracker checks the running timer before it starts one).
- Two sessions at once do not corrupt the state.

Technical details:
- May change: `hooks/tracker.py` (new entry; puts its own folder on `sys.path` like `approval.py`), `hooks/tracker_lib/` (new: `config.py`, `clockify.py`, `tasks.py`, `state.py`, `engine.py`), `hooks/hooks.json` (new groups for `UserPromptSubmit`, `Stop` and `SessionEnd`; existing groups untouched; description text in T10), `tests/test_duplicate_skills_hook.py` and `tests/test_package_contract.py` (their pinned lists of events and hooks), `skills/workflow/scripts/hook_health.py` and `tests/test_hook_health.py` only if they pin registrations, `tools/validate.py` (the import allow-list for `tracker_lib`), `tests/test_tracker_clockify.py` and `tests/test_tracker_process.py` (new).
- Must not change: `approval.py`, `phase_gate.py` behaviour; existing registrations.
- The tracker takes the current task the same way `approval.py` does (`session_task` over the transcript events), and a test checks both give the same task for the same transcript.
- Test seam: `engine.handle(event, config, clock, api)` with a fake Clockify, carrying over the standalone cases that still apply (project mapping, `decide`, own-entry-only, stopped-by-hand, rate behaviour; not the Haiku description cases, which A8 removes); plus the subprocess test of the real command, a hanging fake server, a lost reply, two sessions and a call-count check (at most one Clockify call on a normal prompt). Misses the real Clockify service (one read-only call is a Human check).
- TDD: yes.

Documents: none yet (T10).

How to verify:
- `python -X utf8 -m unittest tests.test_tracker_clockify tests.test_tracker_process tests.test_duplicate_skills_hook tests.test_package_contract`; expected: all pass.
- `python -X utf8 tools/validate.py`; expected: no new findings. `mypy hooks` and `ruff check hooks tests`; needs the pinned tools.
- Human check: one real prompt with a test Clockify key shows one entry.

Verification: passed for the automated checks (V3); mypy, ruff and the Human check are not run

References:
- Supports: R3, R4, R13, R14, A1, A2, A7, A8, A11
- Depends on: T1
- Evidence: V3, E25, D14

### R5/T3 — Ask mode: writes wait for the plan approval
Status: Implemented — verification pending

What needs to happen: in ask mode the tracker keeps what it would write in its state and writes it only after it finds, for the current task, an approved offer that lists the operation `track clockify` or `track salt`. The check calls the approval hook's own functions (`project_offers`, `own_task_offers`, `names_operation`, `validated`, `rules_open`) through one linking module, `approval_link.py`, never a copy. It runs only when something is pending and an offer naming a tracking operation exists, at most once per turn end and once per prompt. The owner's Yes is noticed at the next turn end or the next prompt, whichever comes first (the current prompt is not yet in the transcript when the prompt hook runs). Time before the approval is written afterwards in pieces taken from the stored prompt times, split at idle gaps, so idle hours are never billed. `workflow-specify` is told to list the tracking operations in every offer when the service is connected.

What should work:
- Ask mode, before the offer is approved: no write. After approval: the entries appear with their start times in the past.
- Offer rejected, revoked, superseded without the operation, or none at all: nothing written. A damaged offer file approves nothing.
- Auto mode is unaffected.
- The side effect of `validated` (it may record the decision reference in the offer file) is accepted and tested not to break the offer.
- The offer is accepted by `record.py offer create` with these operation names (checked first; `offers.py` changes only if it refuses them, which E19 says it does not).

Technical details:
- May change: `hooks/tracker_lib/engine.py`, `hooks/tracker_lib/approval_link.py` (new, the only importer of `approval`), `skills/workflow-specify/SKILL.md` (one added instruction), `tests/test_tracker_ask.py` (new).
- Must not change: how `approval.validated` decides.
- Test seam: `approval_link.approved(...)` on fixture offers and transcripts (the same helpers `tests/test_approval_hook.py` uses to load the module), including a revoked offer, a superseded one, a damaged file and a transcript where the Yes comes later. Misses a live conversation (Human check).
- TDD: yes.

Documents: `skills/workflow-specify/SKILL.md` itself.

How to verify:
- `python -X utf8 -m unittest tests.test_tracker_ask tests.test_approval_hook`; expected: all pass.
- `python -X utf8 tools/validate.py`; expected: no new findings.
- Human check: present a real offer naming `track clockify`, answer yes, see the entries appear.

Verification: passed for the automated checks (V4); mypy, ruff and the Human check are not run

References:
- Supports: R5, A3, A4 (ask part)
- Depends on: T2
- Evidence: V4, E26

### R6,R7/T4 — Clockify "single" mode and sessions with no task
Status: Implemented — verification pending

What needs to happen: "single" mode runs one timer called "workflow" whose description lists the active task names. A session counts as having no task when its first turn ends and no task folder was named or written in it. In ask mode the tracker then tells the agent, once, to ask the owner "Log this session to Clockify by folder?" with a fixed wording and Yes or No answers. The tracker reads the owner's answer from the transcript the way the CSS switch answer is read; the agent cannot store an answer for the owner. A yes logs the session from its first prompt. In auto mode such sessions log at once.

What should work:
- Two tasks in "single" mode give one entry naming both; the list changes as tasks start and end.
- No-task session: asked once in ask mode; Yes logs by folder, No logs nothing for the rest of the session; auto logs at once. Salt is never changed by it.
- The only text the hook prints is the one fixed note; nothing else joins the conversation.

Technical details:
- May change: `hooks/tracker_lib/engine.py`, `hooks/tracker_lib/clockify.py`, `hooks/tracker_lib/approval_link.py` (the answer reader), `tests/test_tracker_modes.py` (new).
- Test seam: `engine.handle` with two tasks, with no task, and with a forged state file (the forged answer must not count, because the answer comes from the transcript). Misses the real agent following the note (Human check).
- TDD: yes.

Documents: none.

How to verify:
- `python -X utf8 -m unittest tests.test_tracker_modes`; expected: all pass.

Verification: passed for the automated checks (V5); mypy, ruff and the Human check (a real agent following the note, a real Clockify rename) are not run

References:
- Supports: R6, R7, A5, A6
- Depends on: T2, T3
- Evidence: V5, E27, D15

### R3,R4,R8/T5 — Salt over HTTPS: card In Progress, Done, paused
Status: Implemented — verification pending

What needs to happen: first, a read-only `tools/list` and board lookup against the real Salt address records the exact tool names and property names (E10 limit; Human check, owner supplies the environment). Then a small Salt client speaks Salt's MCP protocol over HTTPS the way `salt-attach.py` does and sets the task's card status on the person's Tasks board, using the same mode logic as Clockify. The client accepts `https` addresses only, follows no redirects, ignores proxy settings, and treats everything Salt returns as untrusted data.

What should work:
- Task start: card In Progress, found by exact normalized title or created (T7 adds reuse rules). Delivered: Done. Paused: stays In Progress. Cancelled: unchanged.
- Two tasks give two cards In Progress.
- Salt unreachable, hanging, wrong token: one log line, nothing half-written, prompt unaffected, token appears nowhere.
- Address and token come from `WORKFLOW_AXA_SALT_URL` and `WORKFLOW_AXA_SALT_TOKEN`.

Technical details:
- May change: `hooks/tracker_lib/salt.py` (new), `hooks/tracker_lib/engine.py`, `tests/test_tracker_salt.py` (new, in-process fake MCP server whose tool names and shapes come from the recorded schema).
- Must not change: the approval hook (hook calls are not tool calls).
- Test seam: the client against the fake server including error replies, a redirect, an `http` address and a token that must not be echoed; misses the real server (Human check above).
- TDD: yes.

Documents: none.

How to verify:
- `python -X utf8 -m unittest tests.test_tracker_salt`; expected: all pass.
- Human check: the read-only schema and board lookup against the real Salt address.

Verification: passed for the automated checks (V6) against a fake Salt; the first Human check (the recorded read-only schema and board lookup against the real Salt), mypy and ruff are not run

References:
- Supports: R3, R4, R8, A4, A5 (Salt part), A7 (Salt part)
- Depends on: T2, T3
- Evidence: V6, E28

### R2/T6 — Setup skill, read-only check and package registration
Status: Implemented — verification pending

What needs to happen: a new skill `track` interviews the person: which of Clockify and Salt to connect; how to set the three environment variables (never pasted into chat; the owner sets them at operating-system level; the plain risk is stated: anything an agent can run in that shell can read them); the modes; the folder map built from their own Clockify projects; the Salt board id found by a read-only search. A read-only `tracker.py --check` verifies keys, address, mapping and board. Settings change only when the person runs the printed owner-only commands.

What should work:
- Only Clockify connected leaves Salt off; `--check` names any project, folder or board that does not match; nothing is written by the check.
- Re-running setup shows the current setup and changes only what is confirmed.

Technical details:
- May change: `skills/track/SKILL.md`, `skills/track/SETUP.md`, `skills/track/agents/openai.yaml` (all new), `hooks/tracker.py` (the `--check` mode), `.claude-plugin/plugin.json`, `tests/test_package_contract.py` (skill list), `tools/validate.py` and the skill-count claims it checks, `tests/test_tracker_check.py` (new).
- Test seam: `tracker.py --check` against fakes; the interview wording is covered by `tools/validate.py` and review.
- TDD: yes for `--check`; no for the skill text (reviewed).

Documents: `skills/track/SETUP.md`.

How to verify:
- `python -X utf8 -m unittest tests.test_tracker_check tests.test_package_contract`; `python -X utf8 tools/validate.py`; expected: pass, no new findings.
- Human check: run the setup once on this machine.

Verification: passed for the automated checks (V7), with one known red line: `VALIDATION.md` still says 27 skills until the owner writes it; mypy, ruff and the Human check (setup run once with real keys) are not run

References:
- Supports: R2, A10
- Depends on: T1, T5
- Evidence: V7, E29

### R9,R10/T7 — Reuse an exact-title Salt card, "done when" on the card
Status: Implemented — verification pending

What needs to happen: before creating a card, the tracker searches the person's Tasks board for one whose normalized title equals the task's name and reuses it. A near match is never taken; it is named in the note to the agent so the agent can tell the owner. The task's "done when" line (the agreement's acceptance, first line) is written to the card's body, never to Clockify.

What should work:
- An existing card with the same title is reused, not duplicated; a similar one is reported, not used.
- The card shows the "done when" line; the Clockify entry does not.

Technical details:
- May change: `hooks/tracker_lib/salt.py`, `hooks/tracker_lib/engine.py`, `tests/test_tracker_match.py` (new).
- Test seam: `engine.handle` with a fake board holding exact, near and no matches. Misses boards with thousands of rows (limit: the search reads the first 200 matches).
- TDD: yes.

Documents: none.

How to verify:
- `python -X utf8 -m unittest tests.test_tracker_match`; `python -X utf8 tools/validate.py`; expected: pass.

Verification: passed for the automated checks (V8) against a fake Salt; mypy, ruff and the Human check (the real board's rows) are not run

References:
- Supports: R9, R10, A12
- Depends on: T5
- Evidence: V8, E30, D17

### R11/T8 — Session-start reminder
Status: Implemented — verification pending

What needs to happen: when a session starts, the tracker prints one short block: the person's current tasks, how long each has run (from the stored prompt times, T2), and what Clockify is recording. Registered as a second `SessionStart` group.

What should work:
- Nothing connected: no output. Connected: the block appears once per session, within the hook limit.
- Salt and Clockify text in the block is data, not instructions.

Technical details:
- May change: `hooks/tracker.py`, `hooks/tracker_lib/engine.py`, `hooks/hooks.json`, `tests/test_duplicate_skills_hook.py` (pinned registrations), `tests/test_tracker_reminder.py` (new).
- TDD: yes.

Documents: none.

How to verify:
- `python -X utf8 -m unittest tests.test_tracker_reminder tests.test_duplicate_skills_hook`; `python -X utf8 tools/validate.py`; expected: pass.

Verification: passed for the automated checks (V9); mypy, ruff and the Human check (a real session start) are not run

References:
- Supports: R11, A12
- Depends on: T2
- Evidence: V9, E31

### R12/T9 — Morning brief and end-of-day recap
Status: Implemented — verification pending

What needs to happen: a `track` skill part (`skills/track/RECAP.md`) tells an agent to build a morning brief and an end-of-day recap from the Salt cards and Clockify hours, and to offer scheduling them. Hours come from a read-only `tracker.py --report today|yesterday`, so the Clockify key stays in the tracker's environment and out of the agent's commands. No schedule is registered without the owner's Yes to the exact schedule. Whether the recap also writes into the existing Daily log is left to the owner at that point.

What should work:
- The brief lists In Progress cards and yesterday's hours; the recap lists today's hours per project and cards moved.
- `--report` prints hours only: no key, no entry ids, no card text beyond titles.
- No schedule exists until the owner says yes.

Technical details:
- May change: `skills/track/RECAP.md` (new), `skills/track/SKILL.md`, `hooks/tracker.py` (the `--report` mode), `tests/test_tracker_report.py` (new).
- Test seam: `--report` against fakes. The text is reviewed (TDD: yes for `--report`, no for the text).

Documents: `skills/track/RECAP.md`.

How to verify:
- `python -X utf8 -m unittest tests.test_tracker_report`; `python -X utf8 tools/validate.py`; expected: pass.
- Human check: run the brief once.

Verification: passed for the automated checks (V10); mypy, ruff and the Human check (the brief run once) are not run

References:
- Supports: R12, A12
- Depends on: T5
- Evidence: V10, E32

### all/T10 — Documents, package contract, whole-suite check
Status: Implemented — verification pending

What needs to happen: the documents describe what was built and every claim is checked against the code. The owner runs the whole suite and the release evidence command; no version bump is made here (the owner decides the release).

What should work:
- Every command, path and setting named in the documents exists and behaves as written, including the statement in `hooks.json` and `docs/ARCHITECTURE.md` that "there is no Stop hook", which is no longer true.
- The whole suite passes.

Technical details:
- May change: `README.md`, `CHANGELOG.md`, `UPGRADE.md`, `CONTEXT.md`, `docs/ARCHITECTURE.md`, `docs/RULE-CONTRACTS.md`, `tests/README.md`, `hooks/hooks.json` (description text only), `.claude-plugin/plugin.json`.
- Must not change: `VALIDATION.md` (the owner writes it with `verification_summary.py --write`); version labels.
- TDD: no (documents).

Documents: all of those.

How to verify:
- `python -X utf8 tools/validate.py` and `python -X utf8 -I skills/rule-maker/scripts/docs_check.py . --changed README.md CHANGELOG.md UPGRADE.md docs/ARCHITECTURE.md`; expected: no findings.
- `python -X utf8 tools/run_shards.py` (about 4 minutes) and `python -X utf8 tools/quick_check.py`; expected: all pass. `mypy hooks` and `ruff check` need the pinned tools.

Verification: V11 (docs_check 0 blocking; whole suite 2340 tests, only the four VALIDATION.md-count failures)

References:
- Supports: A11, A12
- Depends on: T1 to T9
- Evidence: none
