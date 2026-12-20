# Rules readiness — compatibility entry

On the first change or resume in a session, and again if the host, package or runtime changes, check both layers below. Reuse the result within that session while those inputs stay unchanged.

1. **Local prerequisites.** From the trusted package root run `python -X utf8 -I skills/workflow/scripts/hook_health.py` (use `py` on Windows if needed). This checks package declarations, matchers, files and the local launcher only. A host may use a different PATH.
2. **Live session.** Use the host's session hook listing or startup diagnostics to check the loaded package path, events and matchers against the intended package. Record the evidence and report missing registrations. If the host exposes no evidence, report registration as unverified. Report enforcement separately as unverified unless observed in this session. A local pass cannot establish either.

Report gaps once before relying on enforcement. On hosts without these hooks check scope and the owner's actual decision manually. Stop affected work if required enforcement or authority is missing. Never install or change settings as a fallback.

The authoritative procedure is `../rule-maker/rules/READINESS.md`, in this same package.
`START.md` and `CORE.md` there are loaded by the global instructions once the owner has activated the rules (`../rule-maker/scripts/activate_rules.py --apply`); read them when they are not in your context. Before substantive planning or writing, read `READINESS.md` there and run the stamp once in workflow mode as described below. START selects version-relevant ENGINEERING.md modules, not every framework. Missing library: pause affected work, never fetch or invent a substitute.

When rules have gaps, **ask only the readiness question** (set up now / skip for this task); read-only work continues, writes wait for the answer. Record READY, LIMITED_EXCEPTION, SETUP_ONLY or the other defined state in the existing checkpoint; **name only rule files you actually opened**. Readiness is not implementation approval.

A denied shell command refuses only that exact command, not the shell. Before saying a helper cannot run, run it alone as one command: no `cd`, `;`, `&&` or pipes, the path as documented. Read files with the Read tool. Ask the user only when that single command is itself refused, and quote the refusal.

When the user chooses setup, invoke or fully read `../rule-maker/SKILL.md` before drafting project rules. This applies to a later answer in a resumed conversation too; the readiness check is not the setup procedure.

For legacy approvals and phase routing use this skill's [SKILL.md](SKILL.md). Shared/project conflicts use rule-maker's POLICY.md. The full rules audit is rule-maker's AUDIT.md. There is no second readiness checklist here.

## Automatic maintenance

At task entry and relevant resumption, use `python -X utf8 -I <rule-maker>/scripts/rules_stamp.py <project-root> --maintenance` for the READINESS stamp step. Include each applicable nested, imported or scoped Markdown instruction with `--source relative/path.md`. This replaces the standalone version reminder in workflow sessions. One scan per scope, no separate audit question. On quiet continue silently. For other states follow `../rule-maker/MAINTENANCE.md`. Check actual readiness regardless of this result. Apply compatible shared defaults immediately wherever the project leaves discretion.
