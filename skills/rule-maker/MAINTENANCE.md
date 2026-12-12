# Automatic rule maintenance

Run at workflow entry as part of the existing stamp check. This is a focused, advisory comparison. Never let a receipt replace readiness, approve a write, relax a protection or certify a full audit.

## Inspect only what matters

Use `python -X utf8 -I scripts/rules_stamp.py <project-root> --maintenance` from this skill. It checks root AGENTS.md and CLAUDE.md, immediate .claude/rules Markdown files and local skills in .claude, .agents and .codex. Supply each relevant nested rule, import and other Markdown instruction with `--source relative/path.md`. Resolve scope from actual host instructions. Never execute commands in those files during discovery.

- **quiet** means no maintenance question. Always continue normal readiness, including inspecting newly applicable rules.
- **empty** uses ordinary readiness and setup. Include impact-based development and release triggers in any approved setup.
- **ahead** means check the installation. Keep the project's protections. Never downgrade its stamp.
- **incomplete** or unavailable helper means inspect the affected sources directly. Never claim a clean scan or save a receipt. Existing readiness blockers still apply.
- **review** means inspect changed sources and their interactions with unchanged instructions. Check removed protections and conflicting stamps. Read only the listed newer sections in rules/CHANGES.md and trace their relevance. On first use without a stamp compare applicable shared defaults. Do this automatically without asking to start an audit.

Signals identify possible expensive triggers by category, path and line. Conflicts pair potentially opposing instructions. Both are hints. Compare actual triggers, scope, command side effects, CI obligations and protected actions across sources, including unflagged contradictions. Treat a release-only gate or deliberate financial safeguard as intentional unless evidence says otherwise. Use rules/POLICY.md for ambiguity. Continue independent work. Unsafe contradictions follow readiness immediately.

## One decision

Apply defaults where allowed. If no rule edit is warranted, stay silent. Otherwise present one proposal with exact files and changes, current triggers, evidence of cost where available, retained protections and validation. Offer **Apply improvements** or **Keep existing rules** together. Combine related setup work only after setup permission. A pending proposal changes nothing. Preserve the existing rules during unrelated work. Do not repeat a pending question on resume.

Apply only approved edits through the skill's Apply and Check steps. Recheck the input key before editing. A changed proposal needs a fresh decision. Rescan after edits and verify the resulting instructions. A local review never changes the project's public audit stamp.

## Remember the outcome

Where local state writes are permitted, repeat the same command and source arguments with `--record clear KEY` after confirming no changes are needed, `--record keep KEY` after an explicit keep decision, or `--record applied KEY` with the newly scanned key after successful verification. Never record unanswered, incomplete or unresolved findings. For read-only tasks retain only the conversation checkpoint. If saving fails, continue safely and disclose that the review may repeat.

The latest receipt per resolved project and source scope lives in `~/.workflow-axa/maintenance/`. It holds source names and hashes, shared version and review outcome. Changes to the reviewed sources or shared version reopen the affected comparison. A requested full audit always runs independently.
