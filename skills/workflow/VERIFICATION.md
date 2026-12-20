# Choose checks by impact

After a repair, rerun affected checks and review changed interactions. Keep independent integrated review. Reuse identical valid evidence under the rules below. A fast route never removes a mandatory check.

Use this before the offer, after edits and after each repair. Follow project rules, the approved plan, safety boundaries and required specialist checks first. Never silently narrow an existing requirement. Changing a project rule is separate work.

## Trace the effect

Read the diff, callers, translations, test selectors, project scripts and CI triggers. Identify each failure that could reach a user. Apply the highest relevant level and keep coverage of every affected area. File extensions and line counts cannot establish impact. Unclear reach calls for investigation and conservative coverage.

| Level | Effect | Development evidence | Reassess after |
|---|---|---|---|
| 0 copy | Display text only, meaning unchanged | Compare requested wording, affected locales, placeholders, linked assertions and layout risk | 30 s |
| 1 presentation | Style, wrapping, focus or layout | Affected screen sizes, component and accessibility checks | 3 min |
| 2 behavior | Local logic or interaction | Focused unit tests and affected boundary or flow | 5 min |
| 3 business | Money, deadlines, eligibility or legal meaning | Domain tests, edge cases, affected integration and customer journey | 15 min |
| 4 critical | Security, concurrency, migration, shared infrastructure or unknown reach | Relevant broader regression, safety and invariant checks | Estimate first |
| 5 release | Publishing a candidate | Development evidence plus required release gates on the final candidate | Estimate first |

A label swap needs no default database reset, full E2E or model run. Check whether text doubles as a key, accessible name, selector or contract. Escalate a longer label with clipping risk to presentation. Changing when a balance becomes overdue affects business logic even when requested as copy. Check status, amount, old agreements, both locales and the relevant payment flow. Add a browser journey when a failure crosses that boundary. Include unrelated domains only for a dependency or explicit gate.

## Plan and run

For a single obvious check use the existing checkpoint directly. Otherwise use the planner below for expensive, repeated or mixed checks. Name the exact runnable filter, failure it catches, required phase, estimate from recent comparable runs and output destination. Inspect scripts for side effects before execution. Classify released artifacts separately from ordinary delivery. No automatic install, publication or change of authority.

Start cheap failure probes first. Run independent checks together with bounded workers and separate logs when CPU, memory, databases, devices, ports and output paths permit. Serialize conflicting jobs. Record actual elapsed seconds, result, input identity and evidence location in the existing V-ID. At a budget overrun, inspect progress and reassess remaining work before scheduling more. Explain material delays and unavoidable gates. Budgets prompt investigation, never cancellation or a pass. Avoid repeated polling or uploading full logs.

After a failure, rerun the failing case first, then affected consumers. Keep independent green results only with current proof. A failed suite stays failed until a qualifying rerun. A fixed caller alone cannot turn that suite green. Run mandatory suites at their required phase. Group release checks on one candidate and reuse exact candidate CI evidence only where allowed. A required fresh run always runs.

## Evidence and planner

From the project root, pass JSON on standard input to `python -X utf8 -I <workflow>/scripts/verification_plan.py`. Use the installed skill path. The helper reads declared input files and prints advice. It executes no project command and grants no permission.

```json
{"effects":["copy","business"],"affected":["balance","terms"],"checks":[
  {"command":"check balance","covers":["balance"],"seconds":40},
  {"command":"verify model","covers":["balance"],"deterministic":true,"inputs":["model.tla","bounds.cfg"],"environment":"checker and assumptions digest","seconds":900},
  {"command":"release suite","release_only":true,"seconds":1800}
]}
```

Replace examples with real commands. Effect tags are copy, presentation, behavior, business, security, concurrency and infrastructure. Use the same area names for affected and covers, including indirect consumers. Mark every mandatory check due now required=true, and a gate due only on publication release_only=true. Set top-level release=true for publication. Set fresh=true when reuse is forbidden. Verify the proposed coverage manually, including omitted dependencies. Outside and deferred checks are unrun. Missing estimates and excessive serial totals trigger reassessment.

For deterministic checks save the key with a verified pass in the task evidence. On a repeat supply previous with key, result (passed or failed) and measured seconds. Treat “verify evidence” only as a lookup. Compare the original successful log, current full input set, workspace, invocation and environment before reuse. Recompute the key after execution and discard it if inputs moved during the run. Never trust a supplied status alone. Include tests, transitive sources, generated inputs, lockfiles, runtime and configuration. If inputs are incomplete, mutable or uncertain, run fresh.

For concurrent work, map each acceptance item to the check, input snapshot and environment that proved it. After integration verify the combination wherever tickets share a behavior, even when they wrote separate files. Reopen dependent findings if relevant inputs changed. A worker status alone is never evidence.

Formal verification is manual only. An affected model may justify a suggestion. Never invoke a formal skill or generated formal check on routing, approval, resume or worker dispatch. If formal evidence is required but missing, report that gap. During a requested formal check, compare the implementation against the model assumptions again. Key each invariant group on the model and imports, bounds, properties, checker version, options and assumption digest. Rerun affected groups on change or uncertainty. An unchanged model result proves only the modeled properties within those bounds. Always test changed implementation behavior separately.
