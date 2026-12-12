# Worktree dependencies

Read this before proposing a package download, including a fresh worktree without `node_modules` or `vendor`. [TASK-FOLDER.md](TASK-FOLDER.md) "Find the task before creating one" sends you here.

Installs follow "Never install anything" in `../rule-maker/rules/CORE.md`. Check installed tools and the project policy first. If allowed, include the precise install or locked restore in the original offer. Explain the packages, lifecycle scripts and lockfile effects. A project that requires the owner to install still does.

From the dependency project root, run `python -X utf8 -I <plugin>/hooks/approval.py --install-operation "npm ci"` with the actual command. This prints a proposed operation without running it. Copy the full line, including its fingerprint, into `operations`. List affected tracked files in `paths`. Use a separate operation per command. Check the complete operation and the verified decision before each use, including after a resume. An unrelated answer does not cancel it. A withdrawal, different root, edited manifest, lockfile, project configuration or changed risk requires a fresh decision for the affected action. Stop using a grant once its task ends.

Use simple root commands for npm, pnpm, yarn or Composer. For a workspace, unsupported syntax, registry download through npx or a missing helper, use direct explicit permission or an existing install. Never split a refused command to evade a check. On hosts without enforcement, compare the regenerated operation and verify the owner decision yourself. If evidence is missing, keep independent work moving and ask only for the blocked action.

Alternatively link the main checkout's install at the same lockfile where permitted. In a workspace (monorepo) install the linked packages point into the main checkout, so prefer the owner's install there. Remove a link as a link (`rmdir` on Windows, `rm` without `-r`); a recursive delete through it deletes the main checkout's files.
