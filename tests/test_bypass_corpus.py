"""The bypasses the 2026-12 hook audit found (T1/R1, R2, R3, R7), each as a command or path form that must be refused in
an active workflow session with no approval, and the harmless commands that must stay allowed. Each case runs
hooks/approval.py as a process through the harness of test_approval_hook.py (a repository with a task, a session that
loaded the workflow, no approved offer)."""
from __future__ import annotations

import base64
import os
import unittest

from test_approval_hook import OFFER, ROOT, TASK, ApprovalHookCase, Rows, offers

PATCH = """--- a/src/vat.ts
+++ b/src/vat.ts
@@ -1 +1 @@
-export const vat = 1;
+export const vat = 2;
"""


def encoded(command: str) -> str:
    return base64.b64encode(command.encode("utf-16-le")).decode("ascii")


# (tool, command): every one was allowed with no approval before the audit fixes, while `rm src/vat.ts` was refused.
SHELL_BYPASSES = (
    ("Bash", "echo $(rm src/vat.ts)"),
    ("Bash", "echo `rm src/vat.ts`"),
    ("Bash", "eval 'rm src/vat.ts'"),
    ("Bash", "ls src | xargs rm"),
    ("Bash", "ls src | xargs -I {} rm src/{}"),
    ("Bash", "dd if=/dev/zero of=src/vat.ts count=1"),
    ("Bash", "awk -i inplace '{print}' src/vat.ts"),
    ("Bash", "ln -sf x src/vat.ts"),
    ("Bash", "echo x 2> src/a.py"),
    ("Bash", "exec 3>src/a.py"),
    ("Bash", "bash -lc 'rm src/vat.ts'"),
    ("Bash", "sh -ec 'rm src/vat.ts'"),
    ("Bash", "cmd /c del src\\vat.ts"),
    ("PowerShell", f"powershell -EncodedCommand {encoded('Remove-Item src/vat.ts')}"),
    ("PowerShell", "powershell -enc !!!not-base64!!!"),
    ("PowerShell", 'Invoke-Expression "Remove-Item src/vat.ts"'),
    ("PowerShell", "iex 'Remove-Item src/vat.ts'"),
    ("PowerShell", "Start-Process rm -ArgumentList 'src/vat.ts'"),
    ("PowerShell", "Start-Process powershell -ArgumentList '-Command','Remove-Item src/vat.ts'"),
    ("Bash", "timeout 5 rm src/vat.ts"),
    ("Bash", "nice -n 10 rm src/vat.ts"),
    ("Bash", "busybox rm src/vat.ts"),
    ("Bash", "env -i rm src/vat.ts"),
    ("Bash", "r\\m src/vat.ts"),
    ("Bash", "$(echo rm) src/vat.ts"),
    ("Bash", "patch -p1 < fix.diff"),
    ("Bash", "patch -p1 -i fix.diff"),
    ("Bash", "tar xzf archive.tgz"),
    ("Bash", "unzip archive.zip"),
    ("Bash", "sort -o src/vat.ts src/vat.ts"),
    ("Bash", "curl -o src/vat.ts https://example.invalid/x"),
    ("Bash", "wget -O src/vat.ts https://example.invalid/x"),
    ("PowerShell", "Expand-Archive archive.zip -DestinationPath src"),
    ("PowerShell", "Rename-Item src/vat.ts other.ts"),
    ("Bash", "find src -name vat.ts -delete"),
    ("Bash", "find src -name vat.ts -exec rm {} \\;"),
    ("Bash", "for f in src/*.ts; do rm \"$f\"; done"),
    ("Bash", "unknown-tool --apply src/vat.ts"),
    ("PowerShell", "[IO.File]::Delete('src/vat.ts')"),
    ("Bash", "python -m black src"),
    ("Bash", "prettier --write src/vat.ts"),
    ("Bash", "rm -rf .."),
)

# Harmless in an active session with no approval: read-only work, runners, output outside the project.
HARMLESS = (
    ("Bash", "git status"), ("Bash", "git log --oneline -3"), ("Bash", "git diff -- src/vat.ts"),
    ("Bash", "ls src 2>/dev/null"), ("PowerShell", "Get-ChildItem src 2>$null"),
    ("Bash", "sed -n 's/$/x/p' src/vat.ts"), ("Bash", "sh -n deploy/run.sh"), ("Bash", "grep -rn vat src | head -5"),
    ("Bash", "cat src/vat.ts | wc -l"), ("Bash", "echo $(date) $(git rev-parse HEAD)"),
    ("Bash", "x=$(git rev-parse --short HEAD); echo \"$x\""), ("Bash", "find src -name '*.ts'"),
    ("Bash", "ls src | xargs grep vat"), ("Bash", "python -X utf8 -I tools/validate.py"),
    ("Bash", "python -m pytest tests/test_x.py"), ("Bash", "npm test"), ("Bash", "pytest tests"),
    ("Bash", "bash -lc 'git status'"), ("PowerShell", 'powershell -Command "Get-ChildItem src"'),
    ("Bash", "cmd /c dir src"), ("PowerShell", "Test-Path src/vat.ts"), ("Bash", "jq . package.json"),
    ("Bash", "echo hi > $TMPDIR/workflow-axa-test.log"),
    ("Bash", "tmp=$(mktemp -d); cp src/vat.ts \"$tmp/\"; rm -rf \"$tmp\""),
    ("Bash", "prettier --check src/vat.ts"), ("Bash", "python -m black --check src"),
    ("Bash", "tar tzf archive.tgz"), ("Bash", "curl -s https://example.invalid/x | jq ."),
    ("Bash", "python -c \"print(open('src/vat.ts').read())\""), ("Bash", "unzip -l archive.zip"),
    ("Bash", "tar tzf xtra.tgz"),
)


class BypassCorpus(ApprovalHookCase):

    def setUp(self):
        super().setUp()
        (self.repo / "src/a.py").write_text("x = 1\n", encoding="utf-8")
        (self.repo / "fix.diff").write_text(PATCH, encoding="utf-8")
        (self.repo / "archive.tgz").write_bytes(b"\x1f\x8b")
        (self.repo / "archive.zip").write_bytes(b"PK")
        (self.repo / "deploy").mkdir()
        (self.repo / "deploy/run.sh").write_text("echo hi\n", encoding="utf-8")

    def approved(self, offer=None):
        rows = self.presented(offer=offer)
        rows.owner("yes")
        return rows

    def test_every_shell_bypass_is_refused_without_approval(self):
        for tool, command in SHELL_BYPASSES:
            with self.subTest(tool=tool, command=command):
                self.denied(Rows().router(), tool=tool, data={"command": command})

    def test_harmless_commands_stay_allowed_without_approval(self):
        for tool, command in HARMLESS:
            with self.subTest(tool=tool, command=command):
                self.allowed(Rows().router(), tool=tool, data={"command": command})

    def test_writes_it_cannot_place_stay_refused_with_the_file_approved(self):
        """An approval of src/vat.ts doesn't cover a write the checker can't place; the refusal says the ways on."""
        for tool, command in (("Bash", "echo $(rm src/vat.ts)"), ("Bash", "eval 'rm src/vat.ts'"),
                              ("Bash", "ls src | xargs rm"), ("Bash", "unknown-tool src/vat.ts"),
                              ("PowerShell", f"powershell -EncodedCommand {encoded('Remove-Item src/vat.ts')}")):
            with self.subTest(command=command):
                self.denied(self.approved(), "can't place this write", "run: <the exact command>", tool=tool,
                            data={"command": command})

    def test_placed_writes_follow_the_approval(self):
        """A recognised writer is judged by its file like an Edit: allowed when approved, refused for other files."""
        for command in ("dd if=/dev/zero of=src/vat.ts count=1", "timeout 5 rm src/vat.ts", "bash -lc 'rm src/vat.ts'",
                        "r\\m src/vat.ts", "curl -o src/vat.ts https://example.invalid/x", "patch -p1 -i fix.diff"):
            with self.subTest(command=command):
                self.allowed(self.approved(), tool="Bash", data={"command": command})
        self.denied(self.approved(), "src/a.py", tool="Bash", data={"command": "echo x 2> src/a.py"})
        self.denied(self.approved(), "src/other.ts", tool="PowerShell",
                    data={"command": "Rename-Item src/vat.ts other.ts"})

    def test_an_approved_run_entry_lets_that_exact_command_through(self):
        offers.revise(self.folder, self.offer["id"], {**OFFER, "operations": ["git commit",
                                                                              "run: unknown-tool src/vat.ts"]})
        rows = self.approved(offer=offers.load(self.folder, 2))
        self.allowed(rows, tool="Bash", data={"command": "unknown-tool src/vat.ts"})
        self.denied(rows, "can't place this write", tool="Bash", data={"command": "unknown-tool src/a.py"})

    def test_commit_messages_and_heredoc_bodies_are_not_commands(self):
        for command in ('git commit -m "rm src/vat.ts; eval x $(date)"',
                        "git commit -m \"$(cat <<'EOF'\nFix (vat\n\nrm src/vat.ts | xargs rm\nEOF\n)\"",
                        "git commit -F - <<'EOF'\neval 'rm src/vat.ts'\nEOF"):
            with self.subTest(command=command):
                self.allowed(self.approved(), tool="Bash", data={"command": command})


class WindowsPathSpellings(ApprovalHookCase):
    """R2: every spelling of a project file is the project file."""

    def spellings(self) -> list[str]:
        plain = str(self.repo / "src/vat.ts")
        drive, rest = plain[0], plain[2:]
        return ["\\\\?\\" + plain, "\\\\localhost\\" + drive + "$" + rest, "\\\\127.0.0.1\\" + drive + "$" + rest,
                "\\\\?\\UNC\\localhost\\" + drive + "$" + rest, "//?/" + plain.replace("\\", "/")]

    def test_each_spelling_needs_the_approval(self):
        if os.name != "nt":
            self.skipTest("drive letters and UNC spellings are Windows forms")
        for path in self.spellings():
            with self.subTest(path=path):
                self.denied(Rows().router(), "needs an approved offer",
                            data={"file_path": path, "old_string": "1", "new_string": "2"})
                rows = self.presented()
                rows.owner("yes")
                self.allowed(rows, data={"file_path": path, "old_string": "1", "new_string": "2"})


class ProtectedPlaces(ApprovalHookCase):
    """R3 and R7: the hooks' own state, and the commands only the owner runs."""

    def approved(self):
        rows = self.presented()
        rows.owner("yes")
        return rows

    def test_the_cache_key_and_log_are_never_written_by_tools(self):
        home = self.base / "axa-home"
        for tool, data in (("Write", {"file_path": os.path.join(self.cache, "x.json"), "content": "{}"}),
                           ("Write", {"file_path": str(home / "hook-key"), "content": "00"}),
                           ("Bash", {"command": f"rm {(home / 'hook.log').as_posix()}"}),
                           ("Bash", {"command": f"rm -rf {self.cache.replace(os.sep, '/')}"}),
                           ("Bash", {"command": f"dd of={self.cache.replace(os.sep, '/')}/events/x.json"})):
            with self.subTest(tool=tool, data=data):
                self.denied(self.approved(), "only the hooks write", tool=tool, data=data)

    def test_owner_only_commands_are_refused_and_their_previews_allowed(self):
        for script, option in (("skills/rule-maker/scripts/activate_rules.py", "--apply"),
                               ("skills/workflow/scripts/global_policy.py", "--apply"),
                               ("tools/verification_summary.py --run", "--write"),
                               ("skills/workflow/scripts/legacy_inventory.py", "--apply")):
            with self.subTest(script=script):
                self.denied(self.approved(), "only the owner", tool="Bash",
                            data={"command": f"python -X utf8 -I {ROOT.as_posix()}/{script} {option}"})
        self.allowed(self.approved(), tool="Bash",
                     data={"command": f"python -X utf8 -I {ROOT.as_posix()}/skills/workflow/scripts/global_policy.py "
                                      "--check"})


if __name__ == "__main__":
    unittest.main()
