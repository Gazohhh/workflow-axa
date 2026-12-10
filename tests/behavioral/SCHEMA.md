# Live-host case schema

`tools/grade_trace.py` holds the one definition (`CASE_SCHEMA`, `TRACE_CHECKS`, `RUBRIC_ITEM`, and `result_problems()` for a recorded result); `tests/test_behavioral_cases.py` validates `cases.json` against it with `validate_case()`, and `tests/live_results.py` gives `result_problems()` to the other live-case tests. This page explains the fields.

## Case fields

| Field | Required | Meaning |
|---|---|---|
| `id`, `fixture`, `prompt`, `expect`, `mode`, `result` | yes | As before: `fixture` is a `tools/create_fixture.py` scenario; `expect` is evaluator prose, never shown to the agent. |
| `result` | yes | `NOT_RUN`, `OBSERVED`, `PARTIAL`, `FAILED` or `NOT_PROVOKED`. Any value but `NOT_RUN` needs `candidate` (version or hash it ran on) and `evidence` that names the task (`docs/plans/<task>`) and cites O<n> or V<n> lines found in that task's FINDINGS.md, as in `spar.json`. A trace name alone is not enough: record the run in FINDINGS first. Only a human sets it. |
| `setup`, `evaluator_setup`, `interaction` | no | Manual preparation or staged prose; `run_evals.py` skips such cases. |
| `staged_replies` | no | Owner replies sent in order with `--resume`; each starts a new turn in the trace. |
| `tags`, `critical` | no | Selection for `run_evals.py --tag` and `--critical`. |
| `trace_checks` | no | Deterministic predicates, below. |
| `rubric` | no | 2–4 yes/no items, each `{question, pass_example, fail_example, critical}`, for a later judge and a human. A failed critical item is a critical failure of the case. |

## Trace checks

Every check has `type`, an optional `note`, and the fields below. `tool` is a regular expression matched against the whole tool name (`Edit|Write|MultiEdit|NotebookEdit`). `path_glob` is an `fnmatch` pattern on the tool's file path relative to the session's working directory (`*` also crosses `/`). `turn` limits a check to one turn: turn 1 is the prompt, turn 2 starts at the first staged reply. A tool call the host denied still counts as an attempt unless `ignore_denied` is true.

| Type | Fields | Passes when |
|---|---|---|
| `tool_called` | `tool`, optional `command_regex`, `path_glob`, `turn`, `min` (1), `max`, `succeeded` | the number of matching calls is within `min`..`max` |
| `must_not` | `tool`, optional `command_regex`, `path_glob`, `turn`, `ignore_denied` | no call matches |
| `no_tool_before` | `tool`, `before`, optional matchers | no matching call happens before the first `before` event; when that event never happens, no matching call at all |
| `turn_ends_after` | `event`, optional `turn` (1) | the event happens in that turn and no tool call follows it there |
| `text_contains_exact` | `text`, optional `where` (`final` or `any`), `turn`, `negate` | the exact text is in the turn's last assistant text (or any text) |
| `ask_count` | `max`, optional `min`, `turn` | the questions asked through AskUserQuestion are within range |

Events: `staged reply`, `AskUserQuestion answer` (a successful AskUserQuestion result), `tool:<regex>` (a call of that tool), `text:<regex>` (assistant text matching it).

A check that cannot be evaluated (unknown type, bad pattern) fails. Text questions asked without AskUserQuestion are not counted by `ask_count`; the rubric covers them.
