---
name: formal-verify
description: "Manually create, check or maintain a project-specific formal verification skill."
disable-model-invocation: true
---

# Formal verification

Only the owner starts a mode. When unspecified, ask which one. Never run on ticket approval, code change, resume or worker dispatch. Generated skills must also require explicit invocation in both host metadata files. No installations, external services or product fixes. Check scope, resources and `../rule-maker/rules/OPERATIONS.md` before running anything. Respect the approved worker cap and checker budget. Serialize without a reservation.

## Label every result

Give each property one label. They are kinds of evidence, not a ranking.

- **Proved**: a proof tool established the property for every input that meets the stated assumptions, without a size limit.
- **Model checked**: an established model checker, such as TLC, searched every state within stated limits.
- **Exhaustive within bounds: <bound>**: a program tried every case up to that bound, except cases that a shortcut listed under **trusts** may skip. A search written for this project belongs here.
- **Property tested**: generated samples.

Only the first two may be called formal, also in a generated skill's name, titles and file names. Under the label, state what was **checked** (real code or a model), what was **covered** (the bound that finished and what was left out) and what it **trusts**: each stand-in for a real part and each shortcut that skips or merges cases, with its evidence or "assumption, untested".

An unfinished run earns no label at that bound, but report every violation it found.

## check

Find the named local verification skill or an existing documented check for the named property. If absent, suggest create and stop. Read the actual command, inputs, tool version, assumptions and bounds. Check coverage against the current tree including uncommitted changes, moves and new writers. Follow `../workflow/VERIFICATION.md` and rerun when requested. A stale model cannot clear a change. Use installed tools only and redirect incidental output to approved disposable space. Never write project files in this mode.

Report missing dependencies, unsafe commands, resource limits or unknown assumptions as blocked. Show the exact command, covered source and property, bounds, explored cases, exclusions and independent implementation evidence. Label the result as above, and flag a name that claims more. Replay a counterexample against the implementation when safe. Describe each reachable step, the harm and any uncertain mapping. A model-only path is a modeling finding.

## create and maintain

Require approved verification paths. Follow [creation](CREATE.md) for a new check or [maintenance](MAINTAIN.md) for an existing one. Keep any deliberate mutation in an isolated disposable copy, never the owner's files. A separate static model alone cannot detect an implementation mutation. Require a conformance check against real behavior. Preserve the baseline result, demonstrate the fault, then rerun the unmodified copy. Keep a draft if that demonstration cannot run.

Record the checked revision and input digest per property. A blocked or stale result cannot advance that record. For any event trace, translate states and transitions into project terms directly. No visualization plugin is required.
