## 2.4.0 — focused workflow utilities

The package keeps `/workflow` as the only full implementation orchestrator. `task-status`, `resume-task`, `workflow-doctor`, and `plan-review` are narrow local skills so status, recovery, setup diagnosis, or plan challenge do not require starting a new implementation workflow. `codebase-map explain` is inspection-only. Matt's specialist integrations remain external and explicit; the flowchart design remains bundled locally.

A necessity check challenges new abstraction layers before implementation. Domain-modeling is preferred when existing terminology or ownership is unclear. Cold-reader checks protect plain-language usability without removing developer evidence.

# Design decisions and sources

## 2.3.0 — decisions, task identity and reader clarity

The approved update strengthens the existing workflow rather than adding another orchestrator. New substantive goals and material revisions invoke Matt's grilling to discover missing decisions; unchanged approved resumes reuse sourced answers. Task identity is resolved before folder creation, with explicit cases for continuations, extensions, ambiguous candidates and completed work. These rules are auditable instructions, not hard enforcement or live-model proof.

Plain-language-first communication now applies to both skills and all outputs. The approved local flowchart assets/geometry remain unchanged. New maintenance tooling compares stable screenshots without rewriting references. Optional skill-creator and webapp-testing contracts do not alter the required Matt inventory or authorize installations.

Primary sources reviewed 16 October 2026: [Matt grilling](https://raw.githubusercontent.com/mattpocock/skills/main/skills/productivity/grilling/SKILL.md), [writing-for-agents](https://raw.githubusercontent.com/mattpocock/skills/main/skills/productivity/writing-for-agents/SKILL.md), [Claude skills](https://code.claude.com/docs/en/skills), [Agent Skills evaluation](https://agentskills.io/skill-creation/evaluating-skills), [Playwright visual comparisons](https://playwright.dev/docs/test-snapshots), [page readiness](https://playwright.dev/python/docs/api/class-page#page-wait-for-load-state), and Anthropic's [skill-creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator) / [webapp-testing](https://github.com/anthropics/skills/tree/main/skills/webapp-testing). These were source reviews, not installed-skill invocation. API and host behavior should be verified against the actual team installation.

[Validation](../VALIDATION.md) and [the live-host protocol](../tests/behavioral/README.md) distinguish executed checks from authored scenarios. The existing workflow-v2 maintenance record contains R2 approval and current findings; no new per-invocation task folder was added.


## 2.1.0 — grounded understanding and visual approval

The user's approved change adds current-code evidence before proposals and a visible check of understanding after PLAN/TODO preparation, before implementation. Structured decisions stay with grilling; the final review and approval are separate. One workflow entry point invokes a separately useful codebase-map skill. Plain requests need a verified host-loaded routing rule, not merely a plugin installed somewhere on disk.

PLAN/TODO/FINDINGS/DECISIONS remain authoritative; the JSON/HTML projection is revisioned and evidence-linked. The renderer is original Python-standard-library code with inline SVG/CSS and a small local viewer. It borrows the visual-report concept, not upstream text, code, dependencies or the architecture-improvement workflow. The source-fingerprint checker detects changes only to named supplied bytes. Neither it nor Markdown enforces model understanding, identity or permissions.

The renderer was kept dependency-free and intentionally is not a full editable whiteboard. Host policy and model behavior need live integration tests. A file-opening request does not prove display, and no HTML controls approve or execute work.

Primary sources actually checked for this update (2026-10-13):

| Source | Specific relevance |
|---|---|
| [Claude skills](https://code.claude.com/docs/en/skills) | Skill discovery, explicit/implicit use and conditional body loading; support-file instructions. |
| [Claude project instructions](https://code.claude.com/docs/en/memory) | Applicable persistent project rules for ordinary prompts. |
| [Claude plugin manifest](https://code.claude.com/docs/en/plugins-reference) | Register the two local skill directories. |
| [OpenAI skills](https://developers.openai.com/codex/skills/) | Current skill activation and local packaging guidance. |
| [OpenAI AGENTS guidance](https://developers.openai.com/codex/guides/agents-md/) | Host-loaded repository instructions and scope. |
| [Matt's architecture command](https://github.com/mattpocock/skills/blob/main/skills/engineering/improve-codebase-architecture/SKILL.md) | Visual candidates followed by questions; do not chain its refactor process for inspection maps. |
| [Matt's HTML reference](https://github.com/mattpocock/skills/blob/main/skills/engineering/improve-codebase-architecture/HTML-REPORT.md) | Visual before/after concept; CDN and loose-rendering choices are not inherited. |

This update did not re-audit or execute all upstream skills. The 2.0.0 specialist inventory retains its historical provenance. Package test counts and browser limits belong in [VALIDATION.md](../VALIDATION.md), not implied claims of live agent reliability.

## Historical 2.0.0 design and source notes


## Scope

This rebuild applies the user's approval of the supplied workflow review. It retains one entrypoint and task-scoped documentation, while changing conflicting approval, questions, delegation, staging and recovery defaults. The historical review reported reading Matt Pocock's 27 catalogue entrypoints. The
2.0.0 integration rechecked the 11 routed model-invocable entrypoints, relevant wrappers/setup,
selected manual workflows, and skill mechanics. This is source review, not a claim of
executing all 27 skills.

The policy is tailored to this team, not asserted to be a universally best or guaranteed production workflow. In 2.0.0, the applicable Matt Pocock specialists are explicit runtime dependencies,
installed separately, not merely inspiration. Other comparative sources remain design
references. No upstream skill stack is copied into the package.

## Why this shape

The main file keeps the ordered process and authority boundaries. Record templates, nuanced questions, audit criteria and PDF mechanics live behind explicit conditional pointers. This reduces core size without hiding the rules that every implementation needs.

Approval distinguishes user-owned decisions from ordinary execution of a settled approach. A short checkpoint is written before and after meaningful work units; it does not wait for a graceful shutdown. Recovery reconciles records with real files and approval. Cleanup targets obsolete parts of the approved change, not an opportunistic repository refactor.

The workflow removes automatic staging rather than attempting to infer ownership from filenames. It retains optional PDF review while allowing traceable reuse of applicable language approval. Real independent review is preferred; unsupported host capabilities are disclosed instead of simulated.

The core's 1,200-word maintenance check is a local review budget, not a model context limit or evidence of reliability. Structural tests and live behavioral evaluations serve different purposes. Missing real before/after examples from the user are not fabricated; current maintainability examples are explicitly illustrative.

## Primary sources checked on 9 October 2026

| Source | Relevant use and boundary |
|---|---|
| [Anthropic skill authoring](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices) | Concise main instructions and conditional references; a size guideline does not prove reliability. |
| [Agent Skills specification](https://agentskills.io/specification) | Directory/entrypoint conventions and basic metadata. |
| [OpenAI skill guidance](https://developers.openai.com/codex/skills/) | Codex local discovery, invocation and optional display metadata. |
| [OpenAI skill evaluation](https://developers.openai.com/blog/eval-skills) | Evaluate observable outcomes and targeted regressions rather than only formatting. |
| [Claude plugin creation](https://code.claude.com/docs/en/plugins/create) | Local session loading, namespaced invocation and host validation. |
| [Claude plugin evals](https://code.claude.com/docs/en/plugin-evals) | Native evaluations, account usage and keeping reports local; native and skill-creator formats differ. |
| [Matt Pocock: writing-for-agents](https://github.com/mattpocock/skills/blob/main/skills/productivity/writing-for-agents/SKILL.md) | Clear ordered steps, explicit reference triggers and removing duplicated instructions. |
| [Matt Pocock: grilling](https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md) | Separate fact-finding from user decisions; group questions whose prerequisites are settled. |
| [Matt Pocock: codebase-design](https://github.com/mattpocock/skills/blob/main/skills/engineering/codebase-design/SKILL.md) | Evaluate whether an abstraction genuinely removes complexity for its callers. |
| [Anthropic skill-creator](https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md) | Compare an existing skill against a candidate with realistic tasks and reviewed outputs. |
| [Superpowers verification-before-completion](https://github.com/obra/superpowers/blob/main/skills/verification-before-completion/SKILL.md) | Require observed verification for completion claims. |

Installation and CLI behavior can change. Consult installed help and official documentation when a command is unsupported. This ZIP neither configures host permissions nor grants access to external services. The actual checks and unrun host tests are recorded in [VALIDATION.md](../VALIDATION.md).


## 2.0.0 specialist integration

[SPECIALISTS.md](../skills/workflow/SPECIALISTS.md) is the one integration reference:
triggers, exact responsibilities, explicit adapters and exceptions. [SETUP.md](../skills/workflow/SETUP.md)
is loaded for setup/change checks. `skills/workflow/specialists.json` (removed in 2.8.0-rc.37)
was a catalogue, not a native auto-install declaration or an invented immutable upstream lock.

The upstream plugin manifest was observed as 1.3.1 through public web retrieval. Its
source commit and byte-identical archive were not retrievable here. Instead, the checker
fingerprints a team's actual local installation and compares an explicitly approved
inventory. Name matches and disk presence do not establish source authenticity or host
availability. Existing installations may need a compatibility review before this workflow
can use them; 2.0.0 is not a claim that upstream 1.3.1 has passed live integration tests.

The checker is deterministic filesystem work that benefits from a small script. It never
installs, executes a supporting script, enables a plugin, changes a baseline or calls a
network service. Host discovery and actual invocation remain the agent's responsibility.

Additional primary sources reviewed on 9 October 2026:
- [Matt's manifest](https://github.com/mattpocock/skills/blob/main/.claude-plugin/plugin.json) and [installation guide](https://github.com/mattpocock/skills#installation-30-second-setup).
- [Reusable grilling](https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md) and [grill-me wrapper](https://github.com/mattpocock/skills/blob/main/skills/productivity/grill-me/SKILL.md).
- [Code review](https://github.com/mattpocock/skills/blob/main/skills/engineering/code-review/SKILL.md), [TDD](https://github.com/mattpocock/skills/blob/main/skills/engineering/tdd/SKILL.md), [research](https://github.com/mattpocock/skills/blob/main/skills/engineering/research/SKILL.md), and [diagnosing bugs](https://github.com/mattpocock/skills/blob/main/skills/engineering/diagnosing-bugs/SKILL.md).
- [Domain modeling](https://github.com/mattpocock/skills/blob/main/skills/engineering/domain-modeling/SKILL.md), [prototype](https://github.com/mattpocock/skills/blob/main/skills/engineering/prototype/SKILL.md), [PR writing](https://github.com/mattpocock/skills/blob/main/skills/engineering/pr/SKILL.md), and [wizard](https://github.com/mattpocock/skills/blob/main/skills/engineering/wizard/SKILL.md).
- [Skill mechanics](https://github.com/mattpocock/skills/blob/main/skills/productivity/writing-for-agents/SKILL-MECHANICS.md), [Claude skill invocation](https://code.claude.com/docs/en/skills), and [Claude installation management](https://code.claude.com/docs/en/discover-plugins).


## 2.2.0 — approved flowchart design integration (historical)

The external diagram-design dependency below is superseded by the 2.2.1 decision; the approved visual contract is retained.

The owner rejected the first wireflow/card sample and approved the second diagram-design flowchart. The requirement is a real flowchart first, not just a simplified report. Actual source-derived feature behavior is separate from delivery order and structural containment; all needed evidence remains in the same records.

The local workflow still owns context, grilling, plan/task mapping, handoff, cleanup and approval. The local codebase-map now invokes the separate diagram-design specialist for editorial geometry. It packages that design through a deterministic schema-2 renderer, rather than treating renderer output as a specialist invocation. Only diagram-design is added to the catalogue; Matt’s historical entries are not silently upgraded.

Sources reviewed 2026-10-14: https://github.com/cathrynlavery/diagram-design/tree/main/skills/diagram-design , especially SKILL.md, flowchart conventions and style guide. Web review returned skill metadata 2.6. Container DNS prevented a local checkout; no upstream scripts were executed, no upstream license/font assets are bundled, and no immutable revision is asserted. The palette/treatments are referenced from the owner-approved sample, not a claim of brand-font fidelity.

Schema 2 intentionally replaces fixed grid positions and cubic automatic routing. It validates explicit orthogonal geometry, text budgets, focal limits and source/task relationships; browser inspection is still needed for actual type metrics, and semantic source fidelity is an agent/human responsibility. Reports from 2.1 remain unchanged and checkable; silent topology conversion is prohibited.

The approved style is reused without repeat onboarding. No network fonts, brand-site fetching, global profile writes or upstream installs are authorized by preparing a preview. No visual control approves or starts the application change. Existing uncertainties are not resolved by a restyle.


## 2.2.1 — local flowchart only; preserve Matt specialists

The owner clarified that research, debugging, testing, review and other Matt routes
should stay as they were. Only diagram design moves inside codebase-map. The existing
local design contract becomes FLOWCHART-DESIGN.md, with offline assets, renderer and
checks still bundled. No separate diagram skill, upstream self-check, network reference
fetch or first-run style questionnaire is required. Historical attribution is retained,
not treated as a live dependency. This is not a redistribution of the full upstream skill.

The external design entry/adapter/install instructions are removed. Matt's historical
27 entries, eleven model routes and adapters are retained exactly; no METHODS.md
substitutes are introduced. Renderer logic, CSS/JS, schema and example input remain
unchanged apart from the package version emitted in the output manifest. Reports still
need code evidence, resolved material decisions and real user approval before coding.

## 2.5.0 — global artifact lifecycle

A user-provided project audit found agents inventing task/phase/retry output roots alongside tools that retain every run. This package addresses agent defaults globally; it does not claim to repair the repository producers. ARTIFACTS.md is the maintained policy inside workflow. Approved setup deploys one shared user-scope copy and small host activation blocks; no seventh skill or dependency is added.

The helper has preview/check by default and explicit apply. It never touches project artifacts. Known protections, concurrency, required evidence and reusable tools prevent destructive blanket cleanup. Task records and approved flowcharts remain durable. User-specific AGENTS/CLAUDE edits are delivered separately, not embedded in the reusable plugin; no domain glossary change is required.

Primary references checked 26 October 2026: [Claude memory scopes/imports](https://code.claude.com/docs/en/memory) and [Codex instructions](https://developers.openai.com/codex/guides/agents-md/). Instructions are context, not an enforcement or storage-quota mechanism. Tests of setup files are not live behavior tests.

## 2.6.0 — current record, historical agreement

The record model remains Markdown-first: one current checkpoint, actionable TODOs, investigative/verification evidence, and meaningful decision history. Approval, implementation and acceptance are independent. A changed agreement creates a plan revision; progress and attempts do not. The revision log is a section, not a new database or file type.

Adoption is forward-only and evidence-led. Existing paths, identifiers, heading anchors, STATUS.md layouts, historical reviews and reference guides remain valid. Only new work and the active resumed task adopt clearer wording. The package cannot infer current authority from arbitrary Markdown, latest filenames or hashes; the agent must reconcile sources and report unknowns.

Schema 2 gains optional record context without changing graph layout. A task overview shows a dated sourced checkpoint and selected review history, never a live status claim or approval action. A retained pending review is not overwritten to reflect later approval. Standard report inputs and geometry still work unchanged. The fixed runtime/visual design is preserved; new prose sections are scoped separately.

The artifact policy/deployment version is independent of the package version so a documentation improvement does not needlessly rewrite global instructions. Specialist catalogue entries and adapters are preserved. The restored legacy DIAGRAM-DESIGN.md path points to the bundled guide rather than reviving its retired external dependency.


## Rules-readiness gate (2.7 candidate)

The new local rule-maker stores shared standards and supports scoped project setup. Workflow checks readiness before planning/writes without requiring prior skill invocation. Existing adequate rules pass; a file/marker alone cannot. Setup, one-task exceptions, implementation approval and host enforcement are distinct. Read-only discovery and a narrowly authorised bootstrap avoid deadlock.

Sources reviewed 2026-10-29: Claude instruction/hook documentation, Codex instruction/hook documentation, React Hook/effect rules and Vite typecheck guidance. The local rules SOURCES.md records URLs and limits. No auto-installed hooks or updates; no unsupported absolute guarantee. The prior artifact policy and local renderer remain unchanged.

## Shared engineering guidance (2.7.0-rc.2)

The local rule-maker library now has a compact core, an engineering selection table, framework references and version-selection guidance. Only the relevant topic modules load during work; these are references, not new independently competing skills. The read-only version collector reports facts and explicit gaps without executing the project or deciding readiness. Existing specialists receive selected rules and effective project/version context through the established workflow/review routes. General guidance stays central, project agreements stay local, and authoritative task history stays in its existing records.

## Application UI authority

The local ui-design skill applies centrally maintained design.md to application UI. Three modes are distinct: functionality-only by default, approved-kit by scoped authority, and design-authoring only for an explicitly approved design task. Component catalogue/preview choices remain project-specific. A source inspection cannot invent design approval. Keep readiness, behaviour approval, design acceptance and release state distinct in existing records.

The normal local codebase-map viewer remains unchanged and is not the application's style system. Its exemption is limited to producing approved review artifacts. The optional diff triage helper supplies review cues, not compliance proof or enforcement. Existing global references pick up the new local policy after re-reading; no external dependency, hook, automatic installation or blanket old-code migration is introduced.

## Rules audits and source-backed kit catalogues (2.7.0-rc.4)

A task-readiness check is not a full audit. The audit procedure explicitly separates source authority, memory scope, framework coverage, host loading, safe operations and current verification. The local installation helper compares named copies against the trusted running package without claiming remote currency or enforcement. Shared Angular/Ionic/Capacitor modules preserve project-specific contracts. Version facts fingerprint selected configuration without evaluating it.

The UI kit is project-owned. The package provides an inventory/setup/check procedure, adaptable templates and optional bounded JSON reference checking; it contains no newly approved application component or theme. Existing Markdown/catalogue layouts remain valid. Component, variant and pattern approvals are scoped and do not spread to new entries automatically. Fingerprints detect changes but do not authenticate consent or prove complete runtime/style dependency coverage. No additional skill, external provider, runtime manifest per task, preview application or new CSS is mandated.

## Byte-verifiable installs on Windows (2.7.0-rc.5)

The shared library is verified by raw-byte hashes, and that stays strict. A copy that differs only in CRLF line endings is still rejected. The helpers now name that case (`line_ending_only`, or a file-scoped "only by CRLF line endings" refusal), so the fix is a byte-preserving reinstall rather than a search for edits. `.gitattributes` keeps the installable tree LF on Git checkouts, and the manifest writer writes bytes.

A normalised-hash manifest was considered and not adopted: it would change what the manifest means for every reader.

Verification is split. The package's `--candidate` audit compares bytes. The installed copy's `--check-global` verifies global references, because the blocks point at the library of the copy that runs the check.

## Additive screen-flow report (2.7.0-rc.6)

The previous editorial shell remains authoritative. Optional ui_review data renders a connected screen-state flow inside the same report, with referenced design decisions and sources. PNG captures can show actual kit appearance; structured inert schematics are explicitly approximate and need preview authority. This does not add a competing visualizer, automatic kit, raw app execution or approval action. Existing schema-2 reports do not gain UI by default.

Scope/source confirmation is a task decision, not implied by DESIGN.md. Valid explicit selections are reused. A hypothetical example cannot become source evidence for a real project. Old snapshots remain historical, and interrupted install steps remain pending until actually completed.

## Owned skills and rule contracts (2.8.0-rc.37)

The skills that began as copies of other MIT projects (`grilling`, `tdd`, `code-review`, `writing-for-agents`, `codebase-design`, `domain-modeling`, `implement-spec`, `retro`, `simple-english`) are now single texts maintained in this package. The old structure, a copied text followed by a section that overrode it, made the agent read two rule sets that disagreed. Each folder keeps its `LICENSE`. No file under `skills/` names where a skill came from; the credits are in `VENDORED-SKILLS.md`. The hash tables, `tools/vendor_specialists.py`, `skills/workflow/specialists.json` and `skills/workflow/scripts/check_specialists.py` are removed. Optional external specialists stay named in `skills/workflow/SPECIALISTS.md` and are checked only when a step needs one.

`docs/RULE-CONTRACTS.md` writes a contract for each hard rule (when it applies, what blocks it, what checks it) and labels the main rules of every skill as hard rule, procedure or judgment call. Rules that a hook could check but does not are listed as hook candidates; no hook changed. Skill descriptions are shorter, with the main use first, because Claude Code drops the descriptions of rarely used skills when the skill list goes over its budget.

## Offer model and package redesign (2.9.0-rc.1)

The two gates asked the owner for approval in too many forms. A report was needed for every approval, the answer had to quote a revision, and a small change was asked again in each session. The owner's sessions on rc.38 and rc.39 show the cost: many refusals came from a quote the hook couldn't match or a plan it didn't see as presented. Approval is now an **offer** with one question. The offer is a record with an id; its canonical fields are hashed, and a change to them makes a new offer. The hook `approval.py` reads the owner's answer from the conversation and checks it again in later sessions, so a validated approval is never asked again. A later withdrawal or narrowing ends it, and a stop only pauses it. The plan report is built only when the owner asks for it.

Tasks approved before the offer model stay valid without converting them. The owner lists them once with `legacy_inventory.py`, and `phase_gate.py` keeps checking their `Approval:` line. Adding an `Approval:` line later never selects that path. `phase_gate.py` is otherwise a shared library; it retires only after two releases and diagnostics showing no task depends on it.

Reminder hooks that fired on legitimate work (`plain_reply`, `phase_reads`, `truncated_read`) are removed. Each check they made is kept elsewhere or dropped on purpose (RULE-CONTRACTS.md "Removed with their hooks"). Delivery runs `completion_check.py` instead of a Stop hook. `duplicate_skills` names second copies and never blocks.

The CSS rule became one switch per machine, off by default: the owner wanted one easy on/off that every agent reads, set in one place, not in every project. A fresh install is off without anyone doing anything. With the switch off nothing changes. Only the owner's Yes to the exact question turns it on; switching on never widens an approved offer, and a project can stay stricter with `css: never`. The switch protects against an agent writing CSS where nobody wanted it; it is not a lock against a person.

The router picks one recipe from `flows/` for the kind of job, and `FALLBACKS.md` names what to do when a tool or check is missing, so a missing tool no longer stops work silently. The package is smaller: `resume` replaces two status skills, `rule-maker` diagnose replaces `workflow-doctor`, two skills are archived and `simple-english` became reference text. Three user-invoked skills are new: `interrogate`, `no-comments` and `wait-what`.

## Refuse what the hook cannot place (2.16.0)

An audit found the approval hook allowed any shell write it did not recognise, trusted caches anyone could edit, allowed writes when it crashed, and let one task's approval cover another task's session. Each earlier fix had closed one example and the next review found the next. The hook now refuses a write it cannot place, fails closed, signs its caches and binds an approval to its task. The parsing moved into one typed `hooks/lib/` so a fix lands once. Explicit state tables and a bounded model check of offers and pauses, real-shell differential tests and synthetic transcript replays now look for the next example instead of a reviewer. Baselines run once per task and slow suites once at delivery, because re-running a full suite per ticket made tasks slow.

## Small revisions, readable refusals (2.15.0)

A bare-skin session paid a full offer for a footer icon, lost its delegation in a revision and was refused by stale worktrees. `offer extend` adds entries instead of rewriting the offer, and the presentation leads with the difference; the hook's rule that only the presented question and the owner's answer approve stays as it was. For review snapshots the session wrote its review lines through `record.py append`, so a note there costs nothing; a new hook was dropped in the previous retro. The owner chose no exemption for sed and grep text (each one found another bypass in review); the hook only stops reading a comma-less brace as a wildcard and names the worktrees, and any linked folder, so the agent can suggest removing them safely. Source: docs/plans/2026-12-05-retro-bare-skin-session.

## The screen check moves out of task_report (2.14.0)

The renderer already refused an approval-ready task report that hid a visible change, but a report without `task_report` skipped that check, and the template agents start from had none. The owner proposed a refusal like the one for open decisions. The smallest form was to run the existing `screen_change` rule for every approval-ready review: one function in `task_report.py` stays its owner and `render_report.py` calls it when there is no `task_report`. The `reuse` mode rule that each proposed screen names its elements was already there, so no new element field (such as `variant`) was added; it would have broken every existing element. The incident itself came from a stale local copy of `codebase-map`, which no package change reaches. Source: docs/plans/2026-12-05-retro-ui-kit-gate.

## Agent messages are not the owner, and placement reads what runs here (2.13.0)

T3 Code marks a message from another agent with an opening line, as it does for delegated results. The hook drops such a message completely, a stop included, because the owner can still stop the work and an agent's words carry no authority of their own. The placement check for repositories with several worktrees kept refusing commands that change nothing on this machine. It now reads a commit message, the text after `adb shell` and a heredoc that one `record.py` call or `git commit -F -` reads as data as text, not as commands. Every other heredoc is still read, because a review found four ways to run a shell through a dropped body. A project's own test runner gets through an approved offer's `run: <exact command>`, not a project file, because any agent could edit such a file. Source: docs/plans/2026-11-27-retro-fixes.

## The output before the plan, the source before the claim (2.12.0)

The owner reported the cause in the request for this change. Two models agreed on a daily report through many review rounds because both checked it against its plan. Neither asked what the plan left out. The owner saw in one live message that every number was compared with a usual day and none with an earlier period. So a fresh reviewer now reads the finished output without the plan. A left-out question is in no spec, so code-review would have made it a note that starts nothing. It goes to the owner instead, together with the others in one question, because a test reader named 13.

The old source rule (Unslop 5) asked only for a source's name. A wrong section, or a paper that nobody opened, met it, and code-review treated a breach as a style note. The rule now asks for the URL and the words that were read, and a breach is a finding. It stands in WRITING.md because question cards and offers already follow that file. No script checks it: a script cannot tell which sentence relies on a source. In the test runs the old text also caught a wrong section, so the gain for reviewers is not shown yet.

## Host messages are not the owner (2.11.1)

The approval hook reads the owner's words from the transcript, and T3 Code delivers several of its own messages as plain user messages with no origin field: delegated results, context handoffs, restart notes. Recognising them by their opening line, anchored at the start, keeps an owner quoting one later in a message speaking for themselves. A handoff or restart note can carry the owner's real next message after `User message:`; only that part is judged, because dropping the whole message would lose a real "stop". A scan of the local transcripts (files over 300 MB skipped) found four such messages, each new and never a replay. Offer commands are read from the hook's own shell parse instead of text patterns, after a variable holding record.py hid the subcommand from them. Source: docs/spar/2026-11-24-approval-hook-fixes/SPAR.md.

## /spar argues about ideas (2.11.0)

A cross-model spar was judged by whether two models and the owner accepted identical text. That pushed debates towards a bland synthesis everyone could sign, and it spent launches on accept/reject rounds. The owner's definition decided the change: sparring is two models that disagree and agree about ideas. Agreement is now per decision point, quoted in each debater's own words, and labelled only by a mechanical check, so the coordinator can show agreement but never invent it.

Pstack's multi-model skills end with the parent choosing against a rubric, or keeping only reproduced findings, never in consensus. /spar keeps the owner as the judge instead of the coordinator, and borrows the discipline of grading against criteria and checking evidence.

The owner's own factual claims are treated like any other evidence: marked "not yet checked" and verified, after a replay showed same-model helpers adopting one unchecked. The label rule moved into WRITING.md, because labels without their meaning ("do you agree with S4?") showed up in many skills, not only /spar. Source: docs/spar/2026-11-19-architecture-review/SPAR.md.
