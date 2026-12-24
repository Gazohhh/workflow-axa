# Spar: improving the formal-verify skill

## Current position
Revision 4, 2026-12-24. Idea: formal-verify produced a check that was not formal verification in the strict sense; how should the skill change? Budget spent (4 of 4 launches). Coordinator recommendation, accepted by the owner; both debaters held the same direction with differing additions (no point carries the "both debaters agree" label): keep the command; label every result by its assurance, with subject, bound and trust; "formal" only for proof and model checking. Next move: the owner chose "Leave it here".

## Intent and boundaries
Owner's words: "our formal verification is not a real formal verification ... What can we do to improve this and is this the way?"

Constraints: /spar changes no skill files. The skill is manual-only, installs nothing and calls no external services. Formerly copied from cursor/plugins pstack (MIT); the text is now our own.

Success criteria (accepted by the owner):
1. Settles whether the skill keeps the name "formal verification" or relabels what it produces.
2. Says which assurance levels (proof, model check, bounded exhaustive run, generated inputs) the skill may produce and how each is labelled to a client.
3. Decides whether real formal tools (TLA+/TLC, Apalache, Dafny, Lean, Kani, CBMC) become required or preferred, given the no-installations rule.
4. Names the changes to CREATE.md, MAINTAIN.md or check mode, not the wording.
5. Ends with a next move the owner can choose.

## Evidence
- Our skill: `skills/formal-verify/SKILL.md`, `CREATE.md`, `MAINTAIN.md`. CREATE.md is close to word for word the Cursor original. It defines formal verification as "checks every case in a stated scope: every order of steps in a model, every input up to a bound, or every input", names TLA+ as the default for ordering questions, and says: "If no verifier runs on this language, say so, and test the real code with generated inputs, not a hand model of the function." (verified, coordinator)
- SKILL.md forbids installations ("No installations, external services or product fixes") and check mode asks to "Distinguish examples, bounded exploration and unbounded proof." (verified)
- Cursor original (https://raw.githubusercontent.com/cursor/plugins/main/pstack/skills/create-formal-verification-skill/SKILL.md, fetched 2026-12-24): same tool choice text and same fallback; does not forbid installation ("Prefer a tool that the repo's developers can install and run"); renders TLA+ results through a `/statechart` skill. (verified through a fetch agent)
- An earlier run of our skill on a mobile app: the skill it generated runs the app's real TypeScript in Node through esbuild, replaces storage, network and server with hand-written JavaScript models, and exhaustively explores every fault/app-close point up to 1 or 2 faults. Properties are JavaScript assertions. 6.6 million runs, 20 of 20 seeded mutations caught, two real bugs found. Its reasoning: "no ready-made verifier runs this TypeScript". Its own title: "Formal check of the offline part". (verified, coordinator read the file)
- The agent in that thread first called it "bounded model checking on the real code", then agreed with the owner it is "not a formal verification" in the strict sense and offered "exhaustive interruption check". (verified, thread read)
- Assumption: no TLA+, Apalache, Dafny or Kani is installed on the owner's machine (not checked).
- The documents harness keeps a set of visited states and skips repeats (`documents.mjs` lines 351-360, `seen.has(key)`), so it explores states rather than only replaying runs (cited by A, verified by the coordinator).
- The generated skill's own gaps list says "the phone types are assumptions, only Android was tried for real" (SKILL.md line 61; cited by B, verified by the coordinator).
- Lamport's TLA+ tools page separates an explicit-state model checker from mechanically checked proofs (cited by A; not checked by the coordinator).

## Options considered
- **Do nothing.** Rejected by both: the owner was already misled once.
- **Require a real formal tool (TLA+, Dafny, Kani).** Rejected by both: it conflicts with the no-installations rule, and a hand-written TLA+ model of this code would be weaker evidence for bugs that live in the code itself.
- **Rename the skill.** Rejected by both: proof and model checking remain valid routes, so the command name stays.
- **Keep the command and label each result by its assurance.** Both recommend this. They differ on the shape of the label and on what happens when the assurance asked for cannot be reached.

Decision points after the openings:
- DP1 Label shape. A: one list of four levels (proved, model checked, exhaustively tested within bounds, property tested). B: two questions per result (real code or a model? every case, every case up to a bound, or a sample?) plus a list of what is trusted.
- DP2 When the assurance asked for is not reachable. A: report it as blocked and offer the weaker check separately. B: run the weaker check under its lower label and offer the missing install as a separate owner decision.
- DP3 Environment models. B: CREATE.md requires a list of the hand-written phone/server models, each with evidence that it matches the real platform. A: requires an explanation of abstractions and of the link to production, with no separate list.
- DP4 Next move. A: relabel the offline check, then pilot one property in a real model checker next to it and compare. B: relabel the offline check as the test case for the new labels.

Agreed in both openings (not yet a "both debaters agree" label, since the point texts were not sent back): only proof and genuine model checking may say "formal"; the offline check is "exhaustive within bounds"; formal tools are preferred, not required; no-installations stays.

Exchange 1 (last), on the coordinator's six points. No point gets the "both debaters agree" label: on each, both answered agree (or partly mis-framed) but each added a condition the other lacks.
- P1 Label shape. A: "Agree, with one addition. ... Require three accompanying facts for every property": subject, coverage, trust. B: "agree, with one addition ... the bound belongs inside the label, for example 'Exhaustive within bounds: 1 fault'."
- P2 CREATE.md. A: "Agree. ... Prefer a suitable installed prover or model checker. Require one for a formal claim." B: "agree. I'd add that file names and wording follow the label too" (the generated `prove-*.mjs`).
- P3 Stand-in list. A: "Agree. Inventory each stand-in, the behaviour it represents, its supporting evidence and remaining uncertainty." B: "agree. This point carries the most weight."
- P4 MAINTAIN.md and check mode. A: "Mis-framed in part. Track method, coverage, fidelity and outcome independently per property." B: "partly mis-framed ... SKILL.md:15 says 'Report missing dependencies ... as blocked', but O1 says to run the strongest check available."
- P5 Install offer. A: "Offer the exact missing tool, version, installation command and expected benefit separately." B: "agree ... the offer should name the property the tool would raise, and to which label."
- P6 Next move. A: "Use the offline check as the first classification exercise. Report documents at one fault and check-in at two separately." B: "agree ... the relabelled check must be the evidence."
- P7 (added by B) "'Proved' needs a clause on what a proof trusts." A did not answer it as a point; A's P1 requires trust "for every property".
- A also proposes renaming the skill's public description to "Verification and property testing"; B did not address it.

## What changed our thinking
- B's two-question argument (real code or a model; every case, bounded or sampled) moved A off a plain four-level ladder: A now requires subject, coverage and trust on every property.
- A's finding that the harness keeps a visited-state set showed the offline check explores states, so it is more than ordinary testing; A still does not class it as a model checker without documented transitions and a justified state equivalence.
- B found that check mode's "report missing dependencies as blocked" (SKILL.md line 15, verified) conflicts with the owner's fallback decision as written.

## Owner decisions
- Debaters: gpt-6.3-astra vs fresh Claude Opus 5.5. Effort: quick. Record: SPAR.md. Success criteria accepted.
- Checkpoint (a), answered: "No feedback on the openings."
- DP2 answered: when a proof or model check can't be reached, the skill runs the strongest check it can under its lower label, never "formal", and offers the missing tool as a separate install decision.
- "Formal" answered: clients and records say "formally verified" only for a machine-checked proof or a real model checker.
- Installs answered: the run itself installs nothing; the report may propose an exact install, which the owner approves per project.
- Verdict: accepted the coordinator recommendation (description not renamed).
- Check mode answered: a missing tool for an existing check stays blocked for that check; "run weaker, label it" applies to create. Check mode may offer a weaker check as a separate step.
- Next move: leave it here.

## Open questions and dissent
- Check mode's "blocked" rule: settled by the owner (stays blocked in check mode).
- Rename the skill's description (A): not chosen by the owner.
- Renaming `prove-*.mjs` and relabelling that app's check live in the app's own checkout, outside this repo's write scope; needs separate authorization.
- Uncertainty most likely to change the decision: whether a fresh agent following the revised text actually produces the right label, bound and stand-in list instead of "formal". Cheapest test: after the edit, one fresh agent runs `/formal-verify check` on the existing offline check (read-only) and its report is compared with the new rules.

## Handoff brief
Direction: keep `/formal-verify`; every result per property gets one of four unranked labels (Proved, Model checked, Exhaustive within bounds: <bound>, Property tested) plus subject (code/spec), coverage and what it trusts; only Proved and Model checked may say "formal" (O2). CREATE.md: assurance decision before tool; exhaustive state/fault exploration of real code named as an allowed fallback; label in the generated skill's title, file names and hand-off; required stand-in list with evidence or "assumption, untested". MAINTAIN.md and check mode: track label, coverage and trust per property; lowered bound or untested stand-in is disclosed and needs agreement; check mode reports all four levels (today it names three) and keeps "blocked" when an existing check's tool is missing, offering a weaker check only as a separate step. Install offer (O1, O3): exact tool, version, command and the property and label it would raise; nothing installed during a run. Assumptions: the revised text changes agent behaviour (untested).
