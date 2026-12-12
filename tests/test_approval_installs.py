"""Replay install grants through the real offer and legacy hook entry points, without invoking a package manager."""
from __future__ import annotations

import json
import os
import subprocess
import sys

from hook_harness import InProcessMixin
from test_approval_hook import ApprovalHookCase, HOOK, OFFER, Rows, offers


class InstallGrants(InProcessMixin, ApprovalHookCase):
    def setUp(self):
        super().setUp()
        for name in ("package.json", "package-lock.json"):
            (self.repo / name).write_text("{}", encoding="utf-8")

    def operation(self, command, valid=True):
        result = subprocess.run([sys.executable, "-X", "utf8", "-I", str(HOOK), "--install-operation", command],
                                input="", cwd=self.repo, capture_output=True, text=True, encoding="utf-8")
        if valid:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(result.stdout.startswith("install: " + command + " [sha256:"), result.stdout)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result.stdout.strip()

    def approved(self, command="npm ci"):
        self.offer = offers.create(self.folder, dict(OFFER, operations=[self.operation(command)]))
        rows = self.presented()
        rows.owner("Approve from this summary")
        rows.owner("Use the existing test runner.")
        return rows

    def test_exact_restore_survives_unrelated_reply_and_verified_resume(self):
        rows = self.approved()
        self.allowed(rows, tool="Bash", data={"command": "npm ci"})
        self.allowed(self.resumed(), tool="PowerShell", data={"command": "npm ci"}, path=self.sessions / "next.jsonl")
        self.denied(self.resumed("2026-11-15-other"), tool="Bash", data={"command": "npm ci"},
                    path=self.sessions / "other.jsonl")
        self.path.unlink()
        self.denied(self.resumed(), tool="Bash", data={"command": "npm ci"}, path=self.sessions / "missing.jsonl")

    def test_status_is_not_direct_authority_for_another_command(self):
        rows = self.approved()
        for message in ("Run npm ci?", "Install failed", "Did npm ci work?", "The install failed", "Already installed", "npm ci failed"):
            with self.subTest(message=message):
                rows.owner(message)
                self.denied(rows, tool="Bash", data={"command": "npm install unrelated"})

    def test_withdrawal_by_command_survives_an_unrelated_answer(self):
        for command in ("yarn add zod", "npm i", "pnpm add zod"):
            with self.subTest(command=command):
                rows = self.approved(command)
                rows.owner("Do not run " + command)
                rows.owner("Use the existing test runner.")
                self.denied(rows, tool="Bash", data={"command": command})

    def test_ended_tasks_cannot_restore_packages(self):
        rows = self.approved()
        for phase in ("closed", "stopped", "cancelled", "paused"):
            with self.subTest(phase=phase):
                (self.folder / "PLAN.md").write_text(
                    f"## Current checkpoint\n- Updated / phase: 2026-12-12, {phase}\n", encoding="utf-8")
                self.denied(rows, tool="Bash", data={"command": "npm ci"})

    def test_changes_to_inputs_or_policy_block_reuse(self):
        rows = self.approved()
        for name in ("package.json", "package-lock.json", "AGENTS.md", ".npmrc", "npm-shrinkwrap.json"):
            with self.subTest(name=name):
                path = self.repo / name
                before = path.read_bytes() if path.exists() else None
                path.write_bytes(b'{"changed":true}')
                self.denied(rows, tool="Bash", data={"command": "npm ci"})
                if before is None:
                    path.unlink()
                else:
                    path.write_bytes(before)
        (self.folder / "PLAN.md").write_text("## Current checkpoint\n- Rules: NEEDS_SETUP\n", encoding="utf-8")
        self.denied(rows, tool="Bash", data={"command": "npm ci"})

    def test_install_is_exact_even_after_resume(self):
        command = "npm install --save-dev vitest@2.1.0"
        rows = self.approved(command)
        self.allowed(rows, tool="Bash", data={"command": command})
        for other in ("npm ci", "npm install vitest", command + " more", command + " && npm install other",
                      "cd src && " + command, "npx vitest"):
            with self.subTest(other=other):
                self.denied(rows, tool="Bash", data={"command": other})
        rows.owner("Don't install any packages.")
        rows.owner("How many tests passed?")
        self.denied(rows, tool="Bash", data={"command": command})
        self.denied(self.resumed(), tool="Bash", data={"command": command}, path=self.sessions / "resume.jsonl")

    def test_no_offer_no_grant_and_legacy_does_not_inherit_grants(self):
        self.denied(Rows().router(), tool="Bash", data={"command": "npm ci"})
        rows = self.approved()
        event = self.event(rows, tool="Bash", data={"command": "npm ci"})
        result = subprocess.run([sys.executable, "-X", "utf8", "-I", str(HOOK.with_name("phase_gate.py"))],
                                input=json.dumps(event), capture_output=True, text=True, encoding="utf-8",
                                env={**os.environ, "WORKFLOW_AXA_GATE_CACHE": self.cache,
                                     "WORKFLOW_AXA_HOME": str(self.base / "axa-home")})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_explicit_cancellation_is_never_permission_to_install(self):
        rows = self.approved()
        for refusal in ("revoke install permission", "cancel npm ci", "stop installing", "no more npm ci"):
            with self.subTest(refusal=refusal):
                rows.owner(refusal)
                self.denied(rows, tool="Bash", data={"command": "npm ci"})
                self.allowed(rows)
        rows.owner("Revoke the approval and stop installing.")
        self.denied(rows)

    def test_all_generated_verbs_go_through_the_guard(self):
        (self.repo / "composer.json").write_text("{}", encoding="utf-8")
        for command in ("pnpm i", "npm add zod", "npm i", "yarn add zod", "pnpm add zod", "pnpm install",
                        "yarn install", "composer require vendor/package"):
            with self.subTest(command=command):
                self.denied(Rows().router(), tool="Bash", data={"command": command})
                self.allowed(self.approved(command), tool="Bash", data={"command": command})

    def test_manifest_link_and_another_project_do_not_share_an_install(self):
        rows = self.approved()
        self.allowed(rows, tool="Bash", data={"command": "npm ci"})
        other = self.base / "other"
        (other / ".git").mkdir(parents=True)
        for name in ("package.json", "package-lock.json"):
            (other / name).write_bytes((self.repo / name).read_bytes())
        old = self.repo
        self.repo = other
        self.assertNotEqual(self.offer["canonical"]["operations"][0], self.operation("npm ci"))
        try:
            (other / "package.json").unlink()
            (other / "package.json").symlink_to(old / "package.json")
        except OSError as exc:
            self.skipTest(f"cannot create a symlink here: {exc}")
        self.operation("npm ci", valid=False)

    def test_composer_restore_is_bound_to_its_own_lock(self):
        for name in ("composer.json", "composer.lock"):
            (self.repo / name).write_text("{}", encoding="utf-8")
        rows = self.approved("composer install")
        self.allowed(rows, tool="Bash", data={"command": "composer install"})
        (self.repo / "composer.lock").write_text('{"new":1}', encoding="utf-8")
        self.denied(rows, tool="Bash", data={"command": "composer install"})

    def test_unsafe_or_unlocked_restore_cannot_be_authorized_by_generator(self):
        (self.repo / "package-lock.json").unlink()
        for command in ("npm ci", "npm install -g vitest", "npm install --prefix=../elsewhere", "npm i && npm i",
                        "npm install $(echo vitest)", "npm i ../another", "npx vitest"):
            with self.subTest(command=command):
                self.operation(command, valid=False)
