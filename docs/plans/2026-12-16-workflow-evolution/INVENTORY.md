# Inventory at 9f16be2

AXA local registration, MIT. Check matching folder and route with validator and flow tests. For every retained or integrated method test one relevant and one unrelated prompt. Manual methods require explicit invocation. A destination identifies responsibility, not a new command.

## AXA
| Skill | Decision | Activation and ownership |
|---|---|---|
| workflow | Adapt | Use for any request to change, move or delete code or files in a repository, small ones included (features, fixes, refactors), and for research, plans, audits and task resumption, including ordinary prompts, and when asked to write, rewrite or simplify text a person reads. Find the task, check rules, route to the phase skill its records require: clarify, specify, execute or deliver. Explain-only stays read-only. |
| codebase-map | Retain | Draw an evidence-linked flowchart or codebase map, or the workflow's plan report, with the bundled design guide. Visualization only: never implements or approves work. |
| resume | Adapt | Pick up an existing workflow task: report where it really stands (status), continue it safely after a session, account or agent switch (continue), or write a handoff into its records (handoff). Reconciles PLAN/TODO/FINDINGS/DECISIONS with the worktree; never silently creates a new task. |
| plan-review | Adapt | Review plans for missing decisions, unnecessary scope, weak verification and AI slop. Never implement or approve for the owner. |
| rule-maker | Retain | Audit, set up or check a project's agent rules (AGENTS.md, CLAUDE.md) and documentation structure, or diagnose the workflow-axa installation. Use when a readiness check finds gaps, the user asks to set up, update, audit or check them, or asks whether the setup is healthy. Changes a project only after an approved proposal. |
| ui-design | Retain | Use for any application UI work (behavior-only included), in workflow or ordinary requests, and to build or check a design kit or DESIGN.md. Reuse existing classes and IDs; when nothing matches, ask which existing element to mimic. CSS only when the owner switched it on. |
| workflow-clarify | Adapt | Agree a task's behavior before planning: trace journeys, callers and failure paths, and grill only for open user decisions. Use for a new goal, a scope change or a contradictory answer. |
| workflow-specify | Adapt | Turn agreed behavior into scoped tickets, dependencies, checks and the offer for implementation approval; the plan report only when asked. Use after agreement or for a scoped revision. |
| workflow-execute | Adapt | Implement approved tickets, verify and review them, then deliver with evidence. Use only after implementation approval. |
| workflow-deliver | Adapt | Check a finished or stopped task against its evidence and write the delivery record. Use when implementation ends or someone asks whether a task is really done. |
| grilling | Adapt | Find the decisions nobody mentioned, after reading the code. Use through workflow-clarify or to stress-test a plan. Asks only choices that change behavior, scope, safety or compatibility. |
| tdd | Adapt | Test-first development at agreed seams: red, green, refactor. Use when building a feature or fixing a bug test-first, or when a ticket says TDD. |
| code-review | Adapt | Review a diff on two separate axes, Standards and Spec. Use for a task's changes, a branch, a pull request or uncommitted work. Also use for \"what could this change break?\" about a diff, a symbol or a planned change: the blast-radius method, report only. |
| writing-for-agents | Retain | Write and review instructions for agents. Use when creating or editing a skill, AGENTS.md or CLAUDE.md. |
| codebase-design | Retain | Deep-module vocabulary for interface and seam decisions. Use when designing or improving a module's interface, choosing where a seam goes or making code easier to test. |
| domain-modeling | Adapt | Sharpen a project's domain terms and decisions. Use when a term, owner or boundary is unclear or changing, or when editing the glossary (CONTEXT.md or GLOSSARY.md) or an ADR. |
| interrogate | Retain | Ask adversaries to show a concrete failure of a plan or a change, then report reproduced failures, unverified concerns and untested surfaces. Only the user starts it; it reports and changes nothing. |
| no-comments | Retain | Clean up comments in a chosen scope: a fresh reviewer gives each comment a verdict, you check them, the owner approves one offer, then the deletions and reshapes are made without changing behavior. Only the user starts it. |
| wait-what | Retain | Re-explain your last message in plain words when the user types /wait-what because it didn't land. No new work, no change to any offer or decision. |
| spar | Retain | Spar with a fresh Claude and GPT about an idea or a decision until you can choose a next move. You can keep a SPAR.md, then turn it into a workflow plan or not. Only the user starts it; it never implements. |
| verify-app | Adapt | Write or update an app's own verify skill: how to start the app, drive its screens the way a user does, keep the browser away from production and capture evidence, plus a feature map of its screens. Use when a repository has no scripted way to prove behaviour in the running app, to add a screen to its map, or to check the map against the app. |
| reproduce-bug | Retain | Reproduce a bug report in the running app through its verify skill: the exact symptom twice, with video, screenshots and a read-only state check; or check that a known fix commit removes it. Use when someone gives a bug report, asks whether a bug still happens, or asks whether a fix works in the real app. |
## Pstack MIT at 517abfc0311ccf5c1270b638da08229cf3bf140b
Source: cursor/plugins, pstack/skills except Benny under pstack/automations/benny/skills. Verify copied notices with package contract. Deferred entries have no activation.
| Source | Decision | Destination | Reason or trigger |
|---|---|---|---|
| reproduce-and-fix-issues | Retain | reproduce-bug | Reproduce only |
| setup-benny | Reject | none | Host setup or external automation outside scope |
| triage-issue-reports | Reject | none | Host setup or external automation outside scope |
| architect | Retain | codebase-design | Interface planning |
| arena | Defer | none | Outside agreed release scope |
| automate-me | Defer | none | Outside agreed release scope |
| benchmark-checklist | Defer | none | Outside agreed release scope |
| blast-radius | Adapt | blast-radius | Direct impact and shared changes |
| bro | Consolidate | workflow/WRITING | Human readability |
| correct | Integrate | retro | Manual session analysis |
| create-formal-verification-skill | Adapt | formal-verify | Manual proof lifecycle |
| create-verification-skill | Retain | verify-app | Real journeys |
| figure-it-out | Defer | none | Outside agreed release scope |
| how | Retain | workflow | Inspection and records already cover this |
| in-your-own-words | Integrate | workflow-clarify | Unclear outcome |
| interrogate | Retain | interrogate | Existing specialist |
| ketchup-video | Defer | none | Outside agreed release scope |
| ketchup | Integrate | resume | Summarize checkpoint changes |
| maintain-formal-verification-skill | Adapt | formal-verify | Manual proof lifecycle |
| maintain-verification-skill | Retain | verify-app | Real journeys |
| make-bot-ui | Reject | none | Host setup or external automation outside scope |
| no-comments | Retain | no-comments | Existing specialist |
| no-prose | Integrate | rule-maker | Prefer enforceable rules |
| poteto-help | Reject | none | Host setup or external automation outside scope |
| poteto-mode | Reject | none | Host setup or external automation outside scope |
| principle-attack-the-premise | Integrate | grilling | Apply within existing authority when relevant |
| principle-boundary-discipline | Integrate | rule-maker | Apply within existing authority when relevant |
| principle-build-the-lever | Integrate | rule-maker | Apply within existing authority when relevant |
| principle-encode-lessons-in-structure | Integrate | rule-maker | Apply within existing authority when relevant |
| principle-exhaust-the-design-space | Integrate | codebase-design | Apply within existing authority when relevant |
| principle-experience-first | Integrate | ui-design | Apply within existing authority when relevant |
| principle-explain-the-number | Integrate | rule-maker | Apply within existing authority when relevant |
| principle-fix-root-causes | Integrate | rule-maker | Apply within existing authority when relevant |
| principle-foundational-thinking | Integrate | codebase-design | Apply within existing authority when relevant |
| principle-guard-the-context-window | Integrate | workflow-execute | Apply within existing authority when relevant |
| principle-laziness-protocol | Integrate | rule-maker | Apply within existing authority when relevant |
| principle-make-operations-idempotent | Integrate | workflow-execute | Apply within existing authority when relevant |
| principle-migrate-callers-then-delete-legacy-apis | Integrate | rule-maker | Apply within existing authority when relevant |
| principle-minimize-reader-load | Integrate | rule-maker | Apply within existing authority when relevant |
| principle-model-the-domain | Integrate | domain-modeling | Apply within existing authority when relevant |
| principle-never-block-on-the-human | Integrate | workflow-execute | Apply within existing authority when relevant |
| principle-outcome-oriented-execution | Integrate | workflow-execute | Apply within existing authority when relevant |
| principle-prove-it-works | Integrate | workflow-execute | Apply within existing authority when relevant |
| principle-redesign-from-first-principles | Integrate | codebase-design | Apply within existing authority when relevant |
| principle-separate-before-serializing-shared-state | Integrate | workflow-execute | Apply within existing authority when relevant |
| principle-sequence-verifiable-units | Integrate | workflow-specify | Apply within existing authority when relevant |
| principle-subtract-before-you-add | Integrate | rule-maker | Apply within existing authority when relevant |
| principle-test-behavior-not-implementation | Integrate | tdd | Apply within existing authority when relevant |
| principle-type-system-discipline | Integrate | rule-maker | Apply within existing authority when relevant |
| recall | Defer | none | Outside agreed release scope |
| reflect | Integrate | retro | Manual session analysis |
| reframe | Adapt | reframe | Manual terminology research |
| setup-pstack | Reject | none | Host setup or external automation outside scope |
| sharpen | Integrate | workflow-clarify | Unclear outcome |
| show-me-your-work | Retain | workflow | Inspection and records already cover this |
| statechart | Defer | none | Outside agreed release scope |
| swarm | Integrate | workflow-execute | Approved independent work |
| tdd | Retain | tdd | Existing specialist |
| teach | Defer | none | Outside agreed release scope |
| technical-writing | Consolidate | workflow/WRITING | Human readability |
| typescript-best-practices | Defer | none | Outside agreed release scope |
| unslop | Consolidate | workflow/WRITING | Human readability |
| why | Retain | workflow | Inspection and records already cover this |
## Earlier credits
Source pins in VENDORED-SKILLS.md. Compare licenses against ZIP and preserve archive notices.
Matt Pocock 4ae2317: restore retro manually. Keep implement-spec archived. Retain codebase-design and writing-for-agents. Adapt grilling, code-review, domain-modeling and tdd in their existing owners. Verify with owned-skill and workflow tests.
SimpleEnglish a6fcb4f: consolidate common guidance in WRITING, preserve Strict and CHECK. Check preservation of facts and quotes. Pstack verify-app, reproduce-bug, Unslop and blast-radius use the original respective pins in credits. Remove competing impact trigger from code-review.
