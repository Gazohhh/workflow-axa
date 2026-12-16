# Workflow AXA evolution

Agree on what to build through Grilling, approve the smallest clear set of changes, then run independent tickets together and require evidence before closing them.

## Current checkpoint

- Updated / phase: 2026-12-16, implementation delivered with verification limits
- Recipe: architecture with Security and Compatibility. This task covers the cross-cutting design. Classification question not asked.
- Rules: READY for planning. AGENTS.md, installed START, CORE, READINESS, OPERATIONS, project architecture, contracts, test guidance and artifact policy. Stamp NONE, docs check 0 blocking, 11 advisory notes.
- Agreement (gate one): agreed on the displayed plan, D5. Manual Reframe and Formal Verify. Zero-cost evaluation only, D6.
- Offer: #1 approved from summary by owner in chat, 664a5a978862dc35. No later withdrawal.
- Implementation: package 2.20.0 includes the tested hook candidate. See D8 for distribution scope.
- Verification / owner acceptance: V1-V9. No live model or manual formal run. Owner acceptance pending.
- Blockers: confirmed free host sessions unavailable. Manual-only checks await explicit invocation.
- Changed files: package manifest, skills, tests and documentation. See completion.json snapshots and isolated hook candidate.
- Next: check the remote commit and all three installation paths. No paid sessions.

## Scope at a glance

14 tickets, nine playbooks and 26 proposed registrations. Add Reframe and Formal Verify, promote Blast Radius, restore Retro and retain all 22 current skills. T13 audits individual skills and principles before ownership changes. T14 supplies formal verification without requiring new installations.

## What changes for the user

| Today | Proposed result |
|---|---|
| An agent may summarize a long plan before the real decision is visible | Lead with one sentence stating the intended outcome. Ask about only consequential unknowns and explain their consequences. |
| Editing one phrase can repeat the entire behavior field | Show old and new values for the changed requirement, plus every change in permissions, checks or risk. Keep the full record accessible. |
| An offer can already cover multiple tickets, but repeated proposals create extra decisions | Group compatible tickets in one explicit offer. Prefer one contextual answer when unambiguous. Keep numbered answers for disambiguation and compatibility. |
| Impact analysis lives inside Code Review | Promote it to /blast-radius. A playbook calls it while planning and a reviewer proves the assumptions against the final change. |
| Parallel work depends on agent judgment | Compute which approved tickets can run together, reserve resources and verify combined changes. |
| Retro is archived | Restore /retro for explicitly selected sessions. Report recurring causes and suggest testable fixes. |
| Writing advice is consolidated but lengthy checks apply even to chat | Keep one human writing standard. Scale editing effort to the audience and preserve facts. |

## Architecture and cleanup

Use **separation of concerns** and **single ownership**. Each rule has one authoritative home. Other components reference it. Begin with a map of current owners, callers, tests and packaging. Remove duplicated instructions only after the replacement has working callers and coverage. Avoid wholesale folder moves.

| Owner | Responsibility | Boundary |
|---|---|---|
| Workflow router and flows index | Select one playbook by intent, then UI, Security and Compatibility modifiers as needed | Inspect stays read-only. Keep current nine flows and internal paths. |
| Playbook | Choose applicable steps and specialists for this kind of work | Refers to shared approval and verification rules |
| Clarify, Specify, Execute, Deliver | Understand, authorize, build and prove, hand over | A phase calls a skill only for the relevant decision |
| Specialist skill | Own one independently useful method | Returns findings to its caller without widening authority |
| Shared scripts and hooks | Compute state, render exact scope, enforce authority where supported | Host adapters dispatch work. Document differences in enforcement. |
| Task records | Store decisions, ticket dependencies and evidence | One coordinator writes them. Reports and chat are views. |

Use **playbook** for a procedure with branches and exceptions. **Recipe** is today's valid term. Change user-facing labels last. First teach readers to accept both labels, then update writers, prompts, tests and the glossary together. Preserve historical checkpoints, archived reports and existing identifiers.

## How specialists are selected

| Signal | Selection and stopping point |
|---|---|
| New substantive goal or material revision | Clarify invokes Grilling even with a detailed brief. Investigate facts, surface hidden choices, group independent questions and revisit only affected branches. Stop when outcomes and failure paths are understood. Record why no questions remain when settled. |
| Vague outcome | Clarify uses Sharpen to narrow the goal without adding features. |
| Explicit /reframe | Add a new AXA adaptation of Pstack Reframe for terminology research and a rewritten brief. For routine ambiguity, Grilling can suggest this optional study without automatically invoking it. |
| User challenges the explanation, wants design debate, or needs a plan checked | Use wait-what for explanation, Spar for alternatives, Interrogate for adversarial challenge and Plan Review for coverage and feasibility. None substitutes for owner answers. |
| Shared contract, saved data, external consumer or timing changes | Invoke Blast Radius in planning and on the diff. Migration and refactor explicitly reference it. Performance calls it for caching, ordering or lifecycle changes. Compatibility applies across playbooks. Direct impact questions use Inspect. |
| Feature or bug with observable behavior | Use existing TDD at agreed seams, Reproduce Bug when needed, Verify App for missing or stale app journeys and Code Review for integrated work. |
| Independent, authorized tickets | Execute can dispatch a Swarm within owner limits. A single small ticket stays local. |
| Explicit retrospective request | Retro analyzes the selected scope only. No automatic history mining after delivery. |

### Example journeys

**A one-line change.** A verified prior offer says T4 uses “Continue”. The owner asks for “Review order”. Present that exact substitution and the affected label and navigation checks. If the action places an order, stop and resolve the misleading promise. If scope is unchanged except for that label, omit unrelated paragraphs. Preserve UI review obligations.

**A vague feature.** “Let customers cancel bookings.” Start with a one-line goal. Group independent questions. For a settled small change, include the goal in its approval. Check existing cancellation paths. If policy is missing, ask who may cancel, until when, and what happens to payment. Ask refund follow-ups only when relevant. Demonstrate success and late cancellation. An answer to Grilling is not permission to implement.

**An impact question.** “Can we rename this saved field?” Trace producers, old readers, persisted records and rollback. Name a concrete break, the assumption preventing it, and a check using an older record. Report an unproven assumption when no safe probe exists. Direct inspection changes no project file.

**A parallel build.** When an approved offer explicitly displays a worker cap and permits delegation, automatically schedule eligible tickets up to the lower of the approved limit and two workers. A and B have independent resources. C needs verified A. D shares B's database. Start A and B within the cap. A failure holds C, while D waits for the database. A revoked or obsolete attempt cannot close a ticket. Recheck relevant evidence against the combined result. An older offer without a cap never triggers automatic dispatch. Preserve its existing explicit or serial behavior.

**A retrospective.** “Review my last five sessions in this project for approval friction.” Scope by workspace, host and requested count. Report which sessions were accessible and any gaps. Separate observed prompt counts from inferred frustration. Suggest a regression and owner for each recurring issue. Persist only sanitized findings when requested.

## Formal verification

The proposed /formal-verify command adapts both upstream methods. Keep the reusable workflow in AXA and the actual properties, commands and coverage record in the project that owns the code. A project can use its existing checker. Installing a tool or writing a local skill needs the corresponding authority.

| Request | Expected result |
|---|---|
| /formal-verify create | Select one high-consequence property, trace it to implementation steps, choose a suitable checker and generate a runnable project-local skill in the approved location. Detect an existing check before creating another. |
| /formal-verify check | Run an existing check within authorized limits. Report the exact property, evidence and uncovered cases. Without a local check, explain how to create one. Do not silently create or repair files. |
| /formal-verify maintain | Run the old check, inspect covered changes including moves and new writers, repair an outdated model within scope, and rerun. Distinguish stale verification from an actual defect. |

Example for AXA: after an offer is revoked, a later write cannot use it. Show the sequence of events that would violate that rule. A bounded search reports exactly which states or sequences it explored. A test of selected inputs, a bounded model check and a general proof support different claims.

Playbooks can suggest formal verification for approval state transitions, retries or competing worker claims. Only the owner can start create, check or maintain by explicitly requesting that mode. Ticket approval, scheduling and resume never start formal verification automatically. This also applies to generated project skills. Keep ordinary tests, live application verification and human acceptance intact. A playbook recommendation alone grants no permission.

## Explicit exclusions

Keep the renderer, approval provenance, support for old records, licenses and credits, existing tests and all protected-action boundaries. No new always-running service, automatic publication, global edits, installer changes or release actions in this plan. Defer Arena, video recaps, bundled proof engines, Statechart and independent Sharpen, Correct or Reflect commands. Reuse existing approval models. Do not revive archived implement-spec.

## Outcome

T1 and T13 produced [the baseline](BASELINE.md) and [the inventory](INVENTORY.md). T2 to T8 implemented alignment, offers, skill ownership and writing changes. T9 to T11 added bounded scheduling, recovery and combined evidence checks. T12 updated package counts, playbook terminology and legacy readers. T14 added the manual formal specialist. Product edits are in the checkout apart from the isolated hook candidate. Earlier approval records and active installations remain untouched.

See [verification evidence and reviews](FINDINGS.md) and [remaining limits](TODO.md). The owner subsequently requested a commit, push and installation in Codex and both Claude profiles. The 2.20.0 update incorporates the isolated hook changes and accepts both labels. No live host behavior or general performance improvement claimed.
