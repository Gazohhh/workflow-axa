"""The phase gate: after /workflow, code edits and git writes need the current task's recorded approval, quoting the
user's real words (D1 of 2026-11-03-audit-hardening). Task records stay writable; loading a phase grants nothing."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import hook_harness
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks/phase_gate.py"
ROUTER = {"type": "user", "message": {"role": "user", "content":
          "<command-message>workflow</command-message>\n<command-name>/workflow</command-name>\n<command-args>bug</command-args>"}}
APPROVED = '- Approval: revision r1 approved by the owner 2026-11-03: "Yes to both" (report `reviews/plan-r1.html`).'
TASK = "2026-11-03-fix"


def skill(name):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": name}}]}}


def say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def user(content, **extra):
    return {"type": "user", "message": {"role": "user", "content": content}, **extra}


def tool(name, **data):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": data}]}}


def queued(text, kind="human", **extra):
    """A message the owner typed while the agent was working, as Claude Code records it (Putten, 2026-11-07)."""
    data = {"type": "queued_command", "prompt": [{"type": "text", "text": text}],
            "commandMode": "prompt" if kind in ("human", "peer") else "task-notification", "humanTurn": kind == "human"}
    if kind:
        data["origin"] = {"kind": kind}
    return {"type": "attachment", "isSidechain": False, "attachment": data, **extra}


def hook_context(event, *lines):
    """A host-recorded hook context entry, as Claude Code stores the gate's PostToolUse/UserPromptSubmit output."""
    return {"type": "attachment", "attachment": {"type": "hook_additional_context", "hookEvent": event, "content": list(lines)}}


REPORT_PATH = re.compile(r'(?:[A-Za-z]:)?[^\s"\'`]*?docs/plans/[\w.-]+/(?:reviews/)?[\w.-]+\.html')


def hooked(rows, root):
    """The rows as the host records them while the gate's fingerprint hooks run: a report the agent names is first read
    (a fingerprint before the presentation), and each owner answer gets the presented reports' current fingerprints."""
    out, shown = [], {}
    for row in rows:
        content = (row.get("message") or {}).get("content")
        if row.get("type") == "assistant" and isinstance(content, list):
            text = " ".join(str(b.get("text", "")) for b in content if isinstance(b, dict) and b.get("type") == "text")
            for found in REPORT_PATH.findall(text.replace("\\", "/")):
                found = found.lstrip("*_")  # markdown emphasis around the path
                path =Path(found) if re.match(r'^(?:[A-Za-z]:|/)', found) else Path(root) / found
                if path.is_file():
                    rel = "docs/plans/" + found.split("docs/plans/", 1)[1]
                    shown[rel] = path
                    out.append(hook_context("PostToolUse", f"workflow-axa report fingerprint: {rel} sha256={sha(path)}"))
        out.append(row)
        typed = row.get("type") == "user" and not row.get("isSidechain") and "toolUseResult" not in row and (
            isinstance(content, str) or any(isinstance(b, dict) and b.get("type") == "text" for b in content or []))
        typed = typed or (row.get("type") == "attachment" and (row.get("attachment") or {}).get("type") == "queued_command"
                          and ((row.get("attachment") or {}).get("origin") or {}).get("kind") == "human")
        answered = row.get("type") == "user" and isinstance(row.get("toolUseResult"), dict) and "answers" in row["toolUseResult"]
        if (typed or answered) and shown:
            out.append(hook_context("UserPromptSubmit" if typed else "PostToolUse",
                                    *(f"workflow-axa report at owner reply: {rel} sha256={sha(path)}" for rel, path in shown.items()
                                      if path.is_file())))
    return out


def sha(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


CACHE = tempfile.TemporaryDirectory()  # the hook's transcript cache, kept out of the system temp folder


def tearDownModule():
    CACHE.cleanup()


def run_hook(event, process_cwd=None) -> dict | None:
    """The gate's decision, in this process (tests/hook_harness.py, 2.16); the *AsProcess classes below run real
    processes. A test class that points HOOK at another hook (test_approval_hook's reuse of these cases) runs that
    hook as a process, as before."""
    if Path(HOOK) != hook_harness.GATE:
        return hook_harness.gate_process(event, CACHE.name, process_cwd, Path(HOOK))
    return hook_harness.run_gate(event, CACHE.name, process_cwd)


def run_hook_process(event, process_cwd=None) -> dict | None:
    """The gate as the host starts it."""
    return hook_harness.gate_process(event, CACHE.name, process_cwd, HOOK)


class PhaseGateHookTests(unittest.TestCase):
    """Sessions without a task folder (Hooqd and r24 retros), rule-maker, the report guides and the wiring."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "session.jsonl"

    def fire(self, rows, tool_name, tool_input, cwd="D:\\Hooqd"):
        self.path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
        return run_hook({"tool_name": tool_name, "tool_input": tool_input, "transcript_path": str(self.path), "cwd": cwd})

    def test_hooqd_session_is_blocked_before_code_and_push(self):
        # Hooqd retro: investigation, "Let's do that, push when done", then edits and a push with no phase loaded.
        rows = [ROUTER, say("Waiting on you: should I start the fix as a workflow task?"),
                {"type": "user", "message": {"role": "user", "content": "Let's do that, push when done"}}]
        edit = self.fire(rows, "Edit", {"file_path": "D:\\Hooqd\\frontend\\packages\\api\\src\\transport.ts"})
        self.assertEqual(edit["permissionDecision"], "deny")
        self.assertIn("workflow-clarify", edit["permissionDecisionReason"])
        push = self.fire(rows, "Bash", {"command": "cd /d/Hooqd && git fetch -q && git push -q origin master"})
        self.assertIn("git push", push["permissionDecisionReason"])
        # The Hooqd session also edited source from Bash: sed -i and a Python heredoc writing the file.
        for command in ("cd /d/Hooqd/frontend; sed -i 's/a/b/' apps/operator/src/x.tsx",
                        "cd /d/Hooqd/frontend; python - <<'EOF'\np='packages/api/src/transport.ts'\nopen(p,'w').write(s)\nEOF"):
            with self.subTest(command=command):
                self.assertEqual(self.fire(rows, "Bash", {"command": command})["permissionDecision"], "deny")

    def test_a_project_inside_temp_is_still_gated(self):
        # r24 live check: the project lived under AppData/Local/Temp, and `sed -i` there slipped through.
        project = "C:/Users/x/AppData/Local/Temp/claude/s/scratchpad/r22-short"
        sed = {"command": f'cd "{project}" && sed -i "s/Delete/Erase/" index.html app.js'}
        self.assertEqual(self.fire([ROUTER], "Bash", sed, cwd=project)["permissionDecision"], "deny")
        edit = {"file_path": project + "/index.html"}
        self.assertEqual(self.fire([ROUTER], "Edit", edit, cwd=project)["permissionDecision"], "deny")

    def test_direct_canonical_record_write_requires_helper(self):
        target = Path(self.tmp.name) / 'docs/plans/new/PLAN.md'
        target.parent.mkdir(parents=True)
        target.write_bytes(b'original\r\n')
        out = self.fire([ROUTER], 'Write', {'file_path': str(target), 'content': 'replacement'}, cwd=self.tmp.name)
        self.assertIsNotNone(out)
        self.assertEqual(out['permissionDecision'], 'deny')
        self.assertIn('record.py', out['permissionDecisionReason'])
        self.assertEqual(target.read_bytes(), b'original\r\n')

    def test_direct_record_scope_and_transcript_limits(self):
        for name in ('PLAN', 'TODO', 'FINDINGS', 'DECISIONS'):
            for tool_name in ('Write', 'Edit', 'MultiEdit'):
                for path in (f'D:/Hooqd/docs/plans/task/{name}.md',
                             f'D:\\Hooqd\\docs\\plans\\task\\{name}.md',
                             f'/project/docs/plans/task/{name}.md'):
                    with self.subTest(name=name, tool=tool_name, path=path):
                        cwd = '/project' if path.startswith('/') else 'D:/Hooqd'
                        out = self.fire([ROUTER], tool_name, {'file_path': path, 'edits': []}, cwd=cwd)
                        self.assertEqual(out['permissionDecision'], 'deny')
        for name in ('notes.md', 'PLAN.md.bak', 'reviews/PLAN.md'):
            self.assertIsNone(self.fire([ROUTER], 'Write', {'file_path': f'D:/Hooqd/docs/plans/task/{name}'}))
        target = 'D:/Hooqd/docs/plans/task/PLAN.md'
        self.assertIsNone(self.fire([say('ordinary session')], 'Write', {'file_path': target}))
        event = {'tool_name': 'Write', 'tool_input': {'file_path': target}, 'cwd': 'D:/Hooqd'}
        self.assertIsNone(run_hook(event))
        for path in (Path(self.tmp.name) / 'missing.jsonl', Path(self.tmp.name)):
            self.assertEqual(run_hook(dict(event, transcript_path=str(path)))['permissionDecision'], 'deny')

    def test_record_helper_create_update_and_stopped_handoff(self):
        root = Path(self.tmp.name)
        folder = root / 'docs/plans/fresh'
        folder.mkdir(parents=True)
        record = folder / 'PLAN.md'
        helper = ROOT / 'skills/workflow/scripts/record.py'
        for rows, action, text in (([ROUTER], 'new', '# Plan\n'),
                                   ([ROUTER], 'append', 'Planning update\n'),
                                   ([ROUTER, user('Stop this task')], 'append', 'Stopped handoff\n')):
            command = f'python -X utf8 -I "{helper.as_posix()}" {action} "{record.as_posix()}" -'
            self.assertIsNone(self.fire(rows, 'Bash', {'command': command}, cwd=str(root)))
            result = subprocess.run([sys.executable, '-X', 'utf8', '-I', str(helper), action, str(record), '-'],
                                    input=text, capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(record.read_text(encoding='utf-8'), '# Plan\n\nPlanning update\n\nStopped handoff\n')
        out = self.fire([ROUTER, user('Stop this task')], 'Write', {'file_path': str(record)}, cwd=str(root))
        self.assertIn('record.py', out['permissionDecisionReason'])

    def test_allowed_cases(self):
        rows = [ROUTER]
        for tool_name, data in (("Write", {"file_path": "D:/Hooqd/docs/plans/2026-11-03-upload-timeout/notes.md"}),
                                ("Write", {"file_path": "D:/Hooqd/.artifacts/checks/x.log"}),
                                ("Write", {"file_path": "C:/Users/x/AppData/Local/Temp/scratch/note.md"}),
                                ("Bash", {"command": "cd C:/Users/x/AppData/Local/Temp/scratch && sed -i 's/a/b/' n.txt"}),
                                ("Bash", {"command": "sed -i 's/a/b/' docs/plans/t/TODO.md"}),
                                ("Bash", {"command": "git status --short && git diff"}),
                                ("Read", {"file_path": "D:/Hooqd/backend/app.php"})):
            with self.subTest(tool=tool_name, data=data):
                self.assertIsNone(self.fire(rows, tool_name, data))
        self.assertIsNone(self.fire([say("plain session")], "Edit", {"file_path": "D:/Hooqd/frontend/src/a.ts"}))

    def test_a_drive_letter_path_never_resolves_into_the_process_folder(self):
        # WSL run (Python 3.12): pathlib treats "D:/..." as relative on POSIX, so the worktree search walked up to
        # ".", the hook's own folder, found its .git there, and task records counted as project code.
        process = Path(self.tmp.name) / "checkout"
        (process / ".git").mkdir(parents=True)
        self.path.write_text(json.dumps(ROUTER), encoding="utf-8")
        for target in ("D:/Hooqd/docs/plans/2026-11-03-upload-timeout/notes.md", "D:/Hooqd/.artifacts/checks/x.log"):
            with self.subTest(target=target):
                event = {"tool_name": "Write", "tool_input": {"file_path": target}, "transcript_path": str(self.path),
                         "cwd": "D:\\Hooqd"}
                self.assertIsNone(run_hook(event, process_cwd=str(process)))

    def test_rule_maker_may_write_rule_files_only(self):
        # D20: rule-maker writes the rules-checked line into AGENTS.md during setup or audit, without a phase.
        rows = [ROUTER, skill("workflow-axa:rule-maker")]
        for tool_name, data in (("Edit", {"file_path": "D:/Hooqd/AGENTS.md"}),
                                ("Edit", {"file_path": "D:/Hooqd/.claude/rules/frontend.md"}),
                                ("Bash", {"command": "cd /d/Hooqd && sed -i 's/1.7.0/1.8.0/' AGENTS.md"})):
            with self.subTest(data=data):
                self.assertIsNone(self.fire(rows, tool_name, data))
        self.assertEqual(self.fire(rows, "Edit", {"file_path": "D:/Hooqd/src/a.ts"})["permissionDecision"], "deny")
        both = {"command": "cd /d/Hooqd && sed -i 's/1.7.0/1.8.0/' AGENTS.md src/a.ts"}
        self.assertEqual(self.fire(rows, "Bash", both)["permissionDecision"], "deny")  # judged per file
        self.assertEqual(self.fire([ROUTER], "Edit", {"file_path": "D:/Hooqd/AGENTS.md"})["permissionDecision"], "deny")

    def test_report_render_waits_for_the_report_guides(self):
        # Round v3: in all four worktrees the report guides were read only after the Stop hook asked, so reports
        # were rendered (and in r22 went stale) before the rules for writing them were read.
        render = {"command": "python -X utf8 -I D:/workflow-axa/skills/codebase-map/scripts/render_report.py --input p.json --output docs/plans/t/reviews/p.html"}
        rows = [ROUTER, skill("workflow-axa:workflow-specify")]
        denied = self.fire(rows, "Bash", render)
        self.assertEqual(denied["permissionDecision"], "deny")
        self.assertIn("workflow/WRITING.md", denied["permissionDecisionReason"])
        self.assertIn("codebase-map/TASK-REPORT.md", denied["permissionDecisionReason"])
        self.assertIn("workflow/WRITING-FOR-REVIEW.md", denied["permissionDecisionReason"])
        read = lambda rel: {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read",
                            "input": {"file_path": f"D:/workflow-axa/skills/{rel}"}}]}}
        rows += [read("workflow/WRITING.md"), read("codebase-map/TASK-REPORT.md"), read("codebase-map/UI-FLOW.md"),
                 read("codebase-map/FLOWCHART-DESIGN.md")]
        # Speed 2.10: the report prose rules and the cold-reader check moved out of WRITING.md into an on-demand
        # file; the render still waits for it, after specify and after deliver.
        for phase in ("workflow-specify", "workflow-deliver"):
            with self.subTest(phase=phase):
                held = self.fire([ROUTER, skill(f"workflow-axa:{phase}")] + rows[2:], "Bash", render)
                self.assertEqual(held["permissionDecision"], "deny")
                self.assertIn("workflow/WRITING-FOR-REVIEW.md", held["permissionDecisionReason"])
                self.assertNotIn("workflow/WRITING.md,", held["permissionDecisionReason"])
        rows += [read("workflow/WRITING-FOR-REVIEW.md")]
        self.assertIsNone(self.fire(rows, "Bash", render))
        self.assertIsNone(self.fire([say("plain session")], "Bash", render))
        # E5: the router's fallback, reading the phase SKILL.md whole, loads the phase like the skill tool does.
        whole = [ROUTER, read("workflow-specify/SKILL.md")]
        self.assertEqual(self.fire(whole, "Bash", render)["permissionDecision"], "deny")
        self.assertEqual(self.fire(whole, "PowerShell", render)["permissionDecision"], "deny")
        # H2 (2026-11-11) narrows only the Stop hook. This check is a protection and keeps the old loading rule: a
        # whole read with no workflow start, or of a copy outside CLAUDE_PLUGIN_ROOT, still holds the render back.
        unstarted = self.fire([say("explain specify"), read("workflow-specify/SKILL.md")], "Bash", render)
        self.assertEqual(unstarted["permissionDecision"], "deny")
        self.assertIn("codebase-map/TASK-REPORT.md", unstarted["permissionDecisionReason"])
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_ROOT": "C:/plugins/workflow-axa/2.8.0"}):
            self.assertEqual(self.fire(whole + [say("b")], "Bash", render)["permissionDecision"], "deny")

    def test_report_requires_flowchart_guide_for_render_and_preflight(self):
        other_reads = [tool('Read', file_path=f'D:/workflow-axa/skills/{rel}')
                       for rel in ('workflow/WRITING.md', 'codebase-map/TASK-REPORT.md')]
        for phase in ('workflow-specify', 'workflow-deliver'):
            for flag in ('--output docs/plans/t/reviews/plan.html', '--validate-input'):
                command = {'command': f'python render_report.py --input p.json {flag}'}
                rows = [ROUTER, skill(phase)] + other_reads
                out = self.fire(rows, 'Bash', command)
                self.assertIsNotNone(out)
                self.assertIn('FLOWCHART-DESIGN.md', out['permissionDecisionReason'])

    def test_flowchart_guide_read_evidence_and_compaction(self):
        command = {'command': 'python render_report.py --validate-input --input p.json'}
        other = [tool('Read', file_path=f'D:/workflow-axa/skills/{rel}')
                 for rel in ('workflow/WRITING.md', 'codebase-map/TASK-REPORT.md', 'workflow/WRITING-FOR-REVIEW.md')]
        read = {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'guide-read',
                'name': 'Read', 'input': {'file_path': 'D:/workflow-axa/skills/codebase-map/FLOWCHART-DESIGN.md'}}]}}
        good = user([{'type': 'tool_result', 'tool_use_id': 'guide-read', 'content': 'Complete guide'}])
        for result in (None, user([{'type': 'tool_result', 'tool_use_id': 'guide-read', 'is_error': True,
                                  'content': 'Permission denied'}]),
                       user([{'type': 'tool_result', 'tool_use_id': 'guide-read', 'content': 'Warning: output truncated'}]),
                       user([{'type': 'tool_result', 'tool_use_id': 'guide-read', 'content': 'Partial guide'}],
                            toolUseResult={'file': {'startLine': 1, 'numLines': 2, 'totalLines': 40}})):
            rows = [ROUTER, skill('workflow-specify')] + other + [read] + ([result] if result else [])
            self.assertIn('FLOWCHART-DESIGN.md', self.fire(rows, 'Bash', command)['permissionDecisionReason'])
        # A successful whole read before phase loading remains valid in the same context.
        rows = [ROUTER, read, good, skill('workflow-specify')] + other
        self.assertIsNone(self.fire(rows, 'Bash', command))
        rows.insert(3, {'type': 'system', 'subtype': 'compact_boundary', 'content': 'Compacted'})
        self.assertIn('FLOWCHART-DESIGN.md', self.fire(rows, 'Bash', command)['permissionDecisionReason'])
        self.assertIsNone(self.fire(rows + [read, good], 'Bash', command))
        self.assertIsNone(self.fire([say('standalone rendering')], 'Bash', command))
        self.assertIsNone(run_hook({'tool_name': 'Bash', 'tool_input': command, 'cwd': 'D:/Hooqd'}))

    def test_bad_input_is_ignored(self):
        result = subprocess.run([sys.executable, "-X", "utf8", "-I", str(HOOK)], input="nope", capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_hooks_json_wires_it_before_edits_shells_and_mcp_writes(self):
        # E6: the PowerShell tool and MCP write tools were outside the matcher, so the gate never ran for them.
        data = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))
        entry = data["hooks"]["PreToolUse"][0]
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/approval.py", entry["hooks"][0]["command"])  # T17: the offer checker; legacy tasks reach phase_gate through it
        matcher = re.compile(entry["matcher"])
        for name in ("Edit", "Write", "MultiEdit", "NotebookEdit", "Bash", "PowerShell", "mcp__UnityMCP__create_script",
                     "mcp__UnityMCP__manage_script", "mcp__trello__trelloWriteCard", "mcp__x__apply_text_edits",
                     "mcp__claude_ai_Claude_Docs__update", "mcp__x__delete_file", "mcp__x__import_model",
                     "mcp__UnityMCP__execute_code", "Skill"):
            with self.subTest(name=name):
                self.assertTrue(matcher.fullmatch(name))
        for name in ("Read", "Glob", "Grep", "SkillX", "mcp__trello__trelloReadCard", "mcp__x__get_sha"):
            with self.subTest(name=name):
                self.assertFalse(matcher.fullmatch(name))


class ApprovalGateTests(unittest.TestCase):
    """Permission comes from the current task's PLAN.md Approval line and the user's quoted words (E1-E8, D1)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.repo = self.base / "repo"
        (self.repo / ".git").mkdir(parents=True)
        self.sessions = self.base / "sessions"
        self.sessions.mkdir()
        self.path = self.sessions / "current.jsonl"
        self.code = str(self.repo / "src" / "a.ts")

    def task(self, name=TASK, *lines, root=None, report="plan-r1.html"):
        folder = (root or self.repo) / "docs" / "plans" / name
        folder.mkdir(parents=True, exist_ok=True)
        if any("Approval (gate two)" in line for line in lines) and not any("Agreement" in line for line in lines):
            # Two-gate tasks record gate one first (T2 of 2026-11-12-approval-gate-false-refusals).
            lines = ("- Agreement (gate one): agreed 2026-11-03, agreement 1",) + lines
        checkpoint = "\n".join(lines)
        (folder / "PLAN.md").write_text(f"# Task\n\n## Current checkpoint\n- Status: x\n{checkpoint}\n\n## Goal\nx\n",
                                        encoding="utf-8")
        if report:  # the HTML plan report workflow-specify renders
            (folder / "reviews").mkdir(exist_ok=True)
            (folder / "reviews" / report).write_text("<!DOCTYPE html>", encoding="utf-8")
        return folder

    def records(self, name=TASK, root=None):
        """The session writes this task's records, which makes it the current task."""
        return tool("Write", file_path=str((root or self.repo) / "docs/plans" / name / "TODO.md"), content="x")

    def present(self, name=TASK):
        """The agent names the plan report to the user: approval words count only after this."""
        return say(f"Plan report: {self.repo / 'docs/plans' / name / 'reviews/plan-r1.html'}. Approve?")

    def approval(self, words, name=TASK):
        return [self.records(name), self.present(name), user(words)]

    def session(self, path, rows, hooks=True):
        path.write_text("\n".join(json.dumps(row) for row in (hooked(rows, self.repo) if hooks else rows)), encoding="utf-8")

    def fire(self, rows, tool_name, data, cwd=None, transcript=True, hooks=True):
        self.session(self.path, rows, hooks)
        event = {"tool_name": tool_name, "tool_input": data, "cwd": str(cwd or self.repo)}
        if transcript:
            event["transcript_path"] = str(self.path)
        return run_hook(event)

    def decision(self, *args, **kwargs):
        out = self.fire(*args, **kwargs)
        return out and out["permissionDecision"]

    def approved_rows(self):
        self.task(TASK, APPROVED)
        return [ROUTER] + self.approval("Yes to both")

    # Legitimate routes

    def test_an_approved_task_allows_code_edits_shell_writes_and_git(self):
        rows = self.approved_rows()
        for tool_name, data in (("Edit", {"file_path": self.code}),
                                ("Write", {"file_path": self.code}),
                                ("Bash", {"command": "echo x > src/a.ts"}),
                                ("Bash", {"command": "git commit -m x && git push"}),
                                ("PowerShell", {"command": "Set-Content -Path src/a.ts -Value x"}),
                                ("mcp__UnityMCP__create_script", {"path": "Assets/Scripts/X.cs"})):
            with self.subTest(tool=tool_name, data=data):
                self.assertIsNone(self.fire(rows, tool_name, data))

    def test_the_quote_must_be_the_whole_answer_with_conditions(self):
        self.task(TASK, APPROVED)
        for said in (user([{"type": "text", "text": "Yes  to both!"}]), user("yes to both")):
            with self.subTest(said=said):
                rows = [ROUTER, self.records(), self.present(), said]
                self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))
        # Review H1: a slash command's arguments are not consent.
        command = user("<command-message>workflow</command-message>\n<command-name>/workflow</command-name>\n"
                       "<command-args>yes to both</command-args>")
        self.assertEqual(self.decision([ROUTER, self.records(), self.present(), command], "Edit",
                                       {"file_path": self.code}), "deny")

    def test_waived_and_legacy_revisions_count(self):
        for line in ('- Approval: waived for revision r2 by the owner: "skip the report"',
                     '- Approval (gate two): legacy single-gate approval, revision r1: "skip the report"'):
            with self.subTest(line=line):
                self.task(TASK, line)
                rows = [ROUTER] + self.approval("skip the report")
                self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))

    def test_records_and_output_stay_writable_before_approval(self):
        self.task(TASK, "- Approval: not approved; revision r1 proposed")
        rows = [ROUTER, skill("workflow-axa:workflow-clarify"), self.records()]
        plan = self.repo / "docs/plans" / TASK
        for tool_name, data in (("Write", {"file_path": str(plan / "notes.md")}),
                                ("Edit", {"file_path": str(plan / "reviews/plan-r1.json")}),
                                ("Write", {"file_path": str(self.repo / ".artifacts" / TASK / "run.log")}),
                                ("Bash", {"command": f"echo x > docs/plans/{TASK}/notes.md"}),
                                ("Bash", {"command": f"python -X utf8 -I D:/x/record.py set-line docs/plans/{TASK}/PLAN.md a b"}),
                                ("PowerShell", {"command": f"Set-Content -Path docs/plans/{TASK}/x.md -Value y"}),
                                # Hook audit 2026-12 (T1): `2> f` writes f too, so the error log goes to output here;
                                # `ls 2> err.log` in the project is now refused (asserted below).
                                ("Bash", {"command": f"echo x > /dev/null; ls 2> .artifacts/{TASK}/err.log; ls 2>&1 | tee /tmp/x.log"}),
                                ("Bash", {"command": "git status && git diff && git log -1 && git checkout main"}),
                                ("PowerShell", {"command": "Get-Content src/a.ts; Remove-Item $env:TEMP\\x.txt"})):
            with self.subTest(tool=tool_name, data=data):
                self.assertIsNone(self.fire(rows, tool_name, data))
        self.assertIsNotNone(self.fire(rows, "Bash", {"command": "ls 2> err.log"}))

    def test_a_resumed_session_finds_the_quote_in_an_earlier_transcript(self):
        self.task(TASK, APPROVED)
        self.session(self.sessions / "earlier.jsonl", self.approval("Yes to both"))
        rows = [ROUTER, user(f"continue docs/plans/{TASK}")]
        self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))
        # A subagent's transcript (a subfolder, sidechain prompts written by the agent) is not the user's word.
        (self.sessions / "earlier.jsonl").unlink()
        agents = self.sessions / "s1" / "subagents"
        agents.mkdir(parents=True)
        (agents / "agent-1.jsonl").write_text(json.dumps(user("Yes to both", isSidechain=True)), encoding="utf-8")
        (self.sessions / "other.jsonl").write_text(json.dumps(user("Yes to both", isSidechain=True)), encoding="utf-8")
        self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")

    def earlier(self, *later):
        """An earlier session of this project: the plan shown, the owner's approval, then any later messages."""
        rows = self.approval("Yes to both") + [user(words) for words in later]
        self.session(self.sessions / "earlier.jsonl", rows)

    def test_inherited_approval_stops_at_a_later_withdrawal_restriction_stop_or_change(self):
        # P1 live test: approval survives a new session only for the unchanged report and conditions.
        self.task(TASK, APPROVED)
        resumed = [ROUTER, user(f"continue docs/plans/{TASK}")]
        edit = {"file_path": self.code}
        for later, decision, why in ((("looks good",), None, ""),
                                     (("I withdraw that approval",), "deny", "withdraws it"),
                                     (("but nothing in src/b.ts",), "deny", "may restrict it"),
                                     (("stop",), None, "")):  # the resumed session asks to continue
            with self.subTest(later=later):
                self.earlier(*later)
                out = self.fire(resumed, "Edit", edit)
                self.assertEqual(out and out["permissionDecision"], decision)
                if why:
                    self.assertIn(why, out["permissionDecisionReason"])
        self.earlier("stop")
        out = self.fire([ROUTER, user(f"show the state of docs/plans/{TASK} please")], "Edit", edit)
        self.assertIn("nobody has asked to continue", out["permissionDecisionReason"])
        # A restriction the checkpoint records carries over with the approval.
        self.task(TASK, APPROVED, '- Owner restriction, 2026-11-03: "but nothing in src/b.ts"')
        self.earlier("but nothing in src/b.ts")
        self.assertIsNone(self.fire(resumed, "Edit", edit))
        # Report identity is its content (SHA-256), not its timestamp.
        self.earlier()
        report = self.repo / "docs/plans" / TASK / "reviews/plan-r1.html"
        stamp = report.stat()
        report.write_text("<!DOCTYPE html><p>another plan</p>", encoding="utf-8")
        os.utime(report, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))  # changed content, unchanged timestamp
        out = self.fire(resumed, "Edit", edit)
        self.assertIn("not the report that was approved", out["permissionDecisionReason"])
        report.write_text("<!DOCTYPE html>", encoding="utf-8")  # the approved bytes again, with a newer timestamp
        later = (self.sessions / "earlier.jsonl").stat().st_mtime + 60
        os.utime(report, (later, later))
        self.assertIsNone(self.fire(resumed, "Edit", edit))

    def test_approval_needs_the_presented_report_bytes_at_presentation_answer_and_edit(self):
        self.task(TASK, APPROVED)
        rows = [ROUTER] + self.approval("Yes to both")
        edit = {"file_path": self.code}
        self.assertIsNone(self.fire(rows, "Edit", edit))
        # No host fingerprints (an older session or another host): no approval, a focused reconfirmation instead.
        reason = self.fire(rows, "Edit", edit, hooks=False)["permissionDecisionReason"]
        self.assertIn("no fingerprint of plan-r1.html was recorded before it was presented", reason)
        self.assertIn("Reconfirmed (gate two)", reason)
        report = self.repo / "docs/plans" / TASK / "reviews/plan-r1.html"
        shown = f"docs/plans/{TASK}/reviews/plan-r1.html"
        first, other = sha(report), "0" * 64
        presented = [ROUTER, self.records(), hook_context("PostToolUse", f"workflow-axa report fingerprint: {shown} sha256={first}"),
                     self.present()]
        for reply, why in ((other, "changed between its presentation and that answer"), (first, "")):
            with self.subTest(reply=reply[:6]):
                session = presented + [user("Yes to both"),
                                       hook_context("UserPromptSubmit", f"workflow-axa report at owner reply: {shown} sha256={reply}")]
                out = self.fire(session, "Edit", edit, hooks=False)
                self.assertEqual(bool(out), bool(why))
                if why:
                    self.assertIn(why, out["permissionDecisionReason"])
        # The report changed after the owner approved it, in the same session.
        report.write_text("<!DOCTYPE html><p>edited later</p>", encoding="utf-8")
        session = presented + [user("Yes to both"),
                               hook_context("UserPromptSubmit", f"workflow-axa report at owner reply: {shown} sha256={first}")]
        self.assertIn("not the report that was approved", self.fire(session, "Edit", edit, hooks=False)["permissionDecisionReason"])
        # Agent text that imitates the fingerprint record is not host-recorded hook context.
        forged = [ROUTER, self.records(), say(f"workflow-axa report fingerprint: {shown} sha256={sha(report)}"), self.present(),
                  user("Yes to both"), say(f"workflow-axa report at owner reply: {shown} sha256={sha(report)}")]
        self.assertEqual(self.decision(forged, "Edit", edit, hooks=False), "deny")

    def test_the_gate_records_fingerprints_when_a_report_is_used_and_when_the_owner_answers(self):
        folder = self.task(TASK, "- Approval: not approved; revision r1 proposed")
        report = folder / "reviews/plan-r1.html"
        shown = f"docs/plans/{TASK}/reviews/plan-r1.html"
        for data in ({"file_path": str(report)}, {"command": f"cat {shown}"}):
            with self.subTest(data=data):
                out = run_hook({"hook_event_name": "PostToolUse", "tool_name": "Read" if "file_path" in data else "Bash",
                                "tool_input": data, "cwd": str(self.repo)})
                self.assertEqual(out["additionalContext"], f"workflow-axa report fingerprint: {shown} sha256={sha(report)}")
        self.assertIsNone(run_hook({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"},
                                    "cwd": str(self.repo)}))
        self.session(self.path, [ROUTER, self.records(), self.present()], hooks=False)
        out = run_hook({"hook_event_name": "UserPromptSubmit", "prompt": "Yes to both", "transcript_path": str(self.path),
                        "cwd": str(self.repo)})
        self.assertEqual(out["additionalContext"], f"workflow-axa report at owner reply: {shown} sha256={sha(report)}")

    def test_report_fingerprint_resolves_shell_variables_and_working_directories(self):
        folder = self.task(TASK, '- Approval: not approved; revision r1 proposed')
        report = folder / 'reviews/plan-r1.html'
        rel = f'docs/plans/{TASK}/reviews/plan-r1.html'
        task = f'docs/plans/{TASK}'
        good = (
            ('Bash', f'cat {rel}'),
            ('Bash', f'T={task}; head -c 3000 $T/reviews/plan-r1.html'),
            ('Bash', f'T="{task}"; cat "$T/reviews/plan-r1.html"'),
            ('Bash', f'cd {task} && cat reviews/plan-r1.html'),
            ('Bash', f'R="{self.repo.as_posix()}"; cd "$R"; T="{task}"; cat "$T/reviews/plan-r1.html"'),
            ('PowerShell', f"$t = '{task}'; Get-Content \"$t/reviews/plan-r1.html\""),
            # Audit 2026-11-05: forms the literal capture handled before the repair, and a relative path in code.
            ('Bash', f"python -c \"print(open('{rel}', encoding='utf-8').read()[:4000])\""),
            ('Bash', f"python - <<'EOF'\nprint(open('{rel}', encoding='utf-8').read())\nEOF"),
            ('Bash', f'bash -c "cat {rel}"'),
            ('Bash', f'cd {task}/reviews && python -c "print(open(\'plan-r1.html\').read())"'),
        )
        for tool_name, command in good:
            with self.subTest(tool=tool_name, command=command):
                out = run_hook({'hook_event_name': 'PostToolUse', 'tool_name': tool_name,
                                'tool_input': {'command': command}, 'cwd': str(self.repo)})
                self.assertIsNotNone(out)
                self.assertEqual(out['additionalContext'],
                                 f'workflow-axa report fingerprint: {rel} sha256={sha(report)}')
        for command in (f'cat $UNSET/reviews/plan-r1.html',
                        f'cd "$UNSET" && cat {rel}',
                        f'cat ../../outside/{rel}',
                        f'cat {task}/reviews/missing.html',
                        f'cd "$UNSET" && python -c "print(open(\'plan-r1.html\').read())"',
                        f"python - <<'EOF'\nprint(open('$UNSET/reviews/plan-r1.html').read())\nEOF"):
            with self.subTest(unresolved=command):
                self.assertIsNone(run_hook({'hook_event_name': 'PostToolUse', 'tool_name': 'Bash',
                                            'tool_input': {'command': command}, 'cwd': str(self.repo)}))

    def test_variable_path_report_approval_allows_edits_and_resumes_only_in_scope(self):
        folder = self.task(TASK, APPROVED)
        report = folder / 'reviews/plan-r1.html'
        manifest = json.dumps({'schema_version': 1, 'sources': [], 'write_paths': ['src/a.ts']})
        report.write_text(f'<!DOCTYPE html><script type="application/json" id="report-manifest">{manifest}</script>',
                          encoding='utf-8')
        read_cmd = f'T=docs/plans/{TASK}; cat "$T/reviews/plan-r1.html"'
        record = run_hook({'hook_event_name': 'PostToolUse', 'tool_name': 'Bash',
                           'tool_input': {'command': read_cmd}, 'cwd': str(self.repo)})
        self.assertIsNotNone(record)
        rows = [ROUTER, self.records(), tool('Bash', command=read_cmd),
                hook_context('PostToolUse', record['additionalContext']), self.present()]
        self.session(self.path, rows, hooks=False)
        reply = run_hook({'hook_event_name': 'UserPromptSubmit', 'prompt': 'Yes to both',
                          'transcript_path': str(self.path), 'cwd': str(self.repo)})
        self.assertIsNotNone(reply)
        rows += [user('Yes to both'), hook_context('UserPromptSubmit', reply['additionalContext'])]
        self.assertIsNone(self.fire(rows, 'Edit', {'file_path': self.code}, hooks=False))
        self.assertEqual(self.decision(rows, 'Edit', {'file_path': str(self.repo / 'tests/new.py')}, hooks=False), 'deny')
        self.session(self.sessions / 'previous.jsonl', rows, hooks=False)
        resumed = [ROUTER, user(f'Continue docs/plans/{TASK}')]
        self.assertIsNone(self.fire(resumed, 'Edit', {'file_path': self.code}, hooks=False))
        self.assertEqual(self.decision(resumed, 'Edit', {'file_path': str(self.repo / 'tests/new.py')}, hooks=False), 'deny')

    def test_a_mentioned_report_cannot_approve_bytes_the_owner_was_not_shown(self):
        # Audit 2026-11-05: a path merely mentioned in a command (here inside an echo) records the file's real bytes.
        # If the report then changes in a way no hook sees, the answer-time fingerprint differs and approval fails.
        folder = self.task(TASK, APPROVED)
        report = folder / 'reviews/plan-r1.html'
        mention = f'echo "next: docs/plans/{TASK}/reviews/plan-r1.html"'
        record = run_hook({'hook_event_name': 'PostToolUse', 'tool_name': 'Bash',
                           'tool_input': {'command': mention}, 'cwd': str(self.repo)})
        self.assertIsNotNone(record)  # a mention records the current bytes, as the literal capture always did
        report.write_text('<!DOCTYPE html><p>a different plan, written by a script no hook saw</p>', encoding='utf-8')
        rows = [ROUTER, self.records(), tool('Bash', command=mention),
                hook_context('PostToolUse', record['additionalContext']), self.present()]
        self.session(self.path, rows, hooks=False)
        reply = run_hook({'hook_event_name': 'UserPromptSubmit', 'prompt': 'Yes to both',
                          'transcript_path': str(self.path), 'cwd': str(self.repo)})
        rows += [user('Yes to both'), hook_context('UserPromptSubmit', reply['additionalContext'])]
        out = self.fire(rows, 'Edit', {'file_path': self.code}, hooks=False)
        self.assertEqual(out['permissionDecision'], 'deny')
        self.assertIn('changed between its presentation and that answer', out['permissionDecisionReason'])

    def test_the_approved_reports_write_paths_bound_file_writes(self):
        folder = self.task(TASK, APPROVED)
        manifest = json.dumps({"schema_version": 1, "sources": [], "write_paths": ["src/a.ts", "docs/"]})
        (folder / "reviews/plan-r1.html").write_text(
            f'<!DOCTYPE html><script type="application/json" id="report-manifest">{manifest}</script>', encoding="utf-8")
        rows = [ROUTER] + self.approval("Yes to both")
        for tool_name, data in (("Edit", {"file_path": self.code}),
                                ("Write", {"file_path": str(self.repo / "docs/guide/x.md")}),
                                ("Bash", {"command": "echo x > src/a.ts"}),
                                ("Write", {"file_path": str(folder / "notes.md")})):  # other task files stay writable
            with self.subTest(data=data):
                self.assertIsNone(self.fire(rows, tool_name, data))
        for tool_name, data in (("Edit", {"file_path": str(self.repo / "tests/test_a.py")}),
                                ("Bash", {"command": "echo x > tests/new_test.py"}),
                                ("Edit", {"file_path": str(self.repo / "src/b.ts")})):
            with self.subTest(data=data):
                out = self.fire(rows, tool_name, data)
                self.assertEqual(out["permissionDecision"], "deny")
                self.assertIn("outside the files the approved plan may change (src/a.ts, docs/)", out["permissionDecisionReason"])
        self.assertIsNone(self.fire(rows, "Bash", {"command": "git commit -m x"}))  # git stays approval-only
        # A report without write paths keeps approval-only behaviour; a malformed list asks for a re-rendered plan.
        (folder / "reviews/plan-r1.html").write_text("<!DOCTYPE html>", encoding="utf-8")
        self.assertIsNone(self.fire([ROUTER] + self.approval("Yes to both"), "Edit", {"file_path": str(self.repo / "tests/t.py")}))
        bad = json.dumps({"schema_version": 1, "write_paths": "src/"})
        (folder / "reviews/plan-r1.html").write_text(f'<script type="application/json" id="report-manifest">{bad}</script>', encoding="utf-8")
        out = self.fire([ROUTER] + self.approval("Yes to both"), "Edit", {"file_path": self.code})
        self.assertIn("unreadable form", out["permissionDecisionReason"])

    def test_an_earlier_approval_of_another_revision_does_not_carry_over(self):
        self.task(TASK, '- Approval: revision r2 approved by the owner 2026-11-03: "Yes to both" (report `reviews/plan-r2.html`).',
                  report="plan-r2.html")
        self.earlier()  # the owner approved r1's report
        self.assertEqual(self.decision([ROUTER, user(f"continue docs/plans/{TASK}")], "Edit", {"file_path": self.code}), "deny")

    def test_a_resumed_task_is_reconfirmed_on_its_own_line_and_keeps_the_original_quote(self):
        again = '- Reconfirmed (gate two): r1, 2026-11-04: "Still yes to both"'
        edit = {"file_path": self.code}
        rows = [ROUTER, self.records(), self.present(), user("Still yes to both")]
        # No earlier session holds the answer: the gate asks for a focused reconfirmation of the same report.
        self.task(TASK, APPROVED)
        reason = self.fire(rows, "Edit", edit)["permissionDecisionReason"]
        self.assertIn("Reconfirmed (gate two): r1", reason)
        self.assertIn(f"docs/plans/{TASK}/reviews/plan-r1.html", reason)
        self.assertIn("keep this Approval line unchanged", reason)
        folder = self.task(TASK, APPROVED, again)
        self.assertIsNone(self.fire(rows, "Edit", edit))
        self.assertIn(APPROVED, (folder / "PLAN.md").read_text(encoding="utf-8"))
        # It needs the report shown again in this session, the owner's own words, and the same revision.
        self.assertEqual(self.decision([ROUTER, self.records(), user("Still yes to both")], "Edit", edit), "deny")
        for line in ('- Reconfirmed (gate two): r1, 2026-11-04: "Yes, go ahead"',
                     '- Reconfirmed (gate two): r2, 2026-11-04: "Still yes to both"'):
            with self.subTest(line=line):
                self.task(TASK, APPROVED, line)
                self.assertEqual(self.decision(rows, "Edit", edit), "deny")

    def test_a_resumed_session_is_pointed_at_its_existing_task(self):
        # P1 live test: the first block told a resumed session to start workflow-clarify.
        self.task(TASK, APPROVED)
        reason = self.fire([ROUTER, user("Continue the fix task.")], "Edit", {"file_path": self.code})["permissionDecisionReason"]
        self.assertIn(f"Existing tasks here: {TASK}", reason)
        self.assertIn("update its records first", reason)

    def test_a_listed_lightweight_file_is_allowed_and_only_that_file(self):
        self.task(TASK, "- Approval: not required", "- Lightweight edit: `src/a.ts`, README.md — fix a comment typo",
                  report=None)  # a lightweight edit needs no plan report
        rows = [ROUTER, self.records()]
        self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))
        self.assertIsNone(self.decision(rows, "Edit", {"file_path": str(self.repo / "README.md")}))
        self.assertEqual(self.decision(rows, "Edit", {"file_path": str(self.repo / "src/b.ts")}), "deny")
        self.assertEqual(self.decision(rows, "Bash", {"command": "git commit -m typo"}), "deny")

    # E1: a phase name is not approval

    def test_loading_a_phase_grants_nothing(self):
        self.task(TASK, "- Approval: not approved; revision r1 proposed")
        for phase in ("workflow-clarify", "workflow-specify", "workflow-execute", "workflow-deliver"):
            rows = [ROUTER, skill(f"workflow-axa:{phase}"), self.records()]
            with self.subTest(phase=phase):
                self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")
                push = self.fire(rows, "Bash", {"command": "git push origin main"})
                self.assertEqual(push["permissionDecision"], "deny")
                self.assertIn(TASK, push["permissionDecisionReason"])
        self.assertEqual(self.decision([ROUTER, skill("workflow-axa:workflow-execute")], "Edit",
                                       {"file_path": self.code}), "deny")  # no task at all

    def test_an_approval_line_must_approve_a_revision(self):
        for line in ("- Approval: not approved; revision r1",
                     '- Approval: revision r2 proposed, not yet approved: "Yes to both"',
                     '- Approval: pending (report reviews/plan-r1.html): "Yes to both"',
                     '- Approval: approved by the owner: "Yes to both"',
                     "- Approval: revision r1 approved by the owner",
                     "- Agreement: revision r1 agreed"):
            with self.subTest(line=line):
                self.task(TASK, line)
                rows = [ROUTER] + self.approval("Yes to both")
                self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")
        self.task(TASK, APPROVED, "- Agreement: revision r2 proposed (adds export), not agreed")
        rows = [ROUTER] + self.approval("Yes to both")
        self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")

    # E8 / D1: the agent can write the line, not the user's message

    def test_implementation_approval_keeps_separate_acceptance_conditions(self):
        answer = ('Approve the proposed plan-r1.html for implementation. '
                  'Visual acceptance, performance and release remain pending, not waived.')
        approved = f'- Approval: revision r1 approved by owner: "{answer}" (report reviews/plan-r1.html).'
        self.task(TASK, approved)
        rows = [ROUTER] + self.approval(answer)
        self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))
        self.task(TASK, approved.replace('r1 approved by owner', 'r1 pending'))
        self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")

    def test_quoted_refusal_is_not_an_approved_checkpoint(self):
        for answer in ('Not approved', 'Never approved', 'Unapproved', 'Approval is pending', 'Awaiting approval',
                       'Pending', 'Do not implement', 'I withdraw approval', 'No'):
            with self.subTest(answer=answer):
                self.task(TASK, f'- Approval: revision r1 approved: "{answer}" (report reviews/plan-r1.html).')
                rows = [ROUTER] + self.approval(answer)
                self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")

    def test_the_quoted_words_must_come_from_a_real_user_message(self):
        self.task(TASK, APPROVED)
        tool_result = user([{"type": "tool_result", "tool_use_id": "t", "content": "Yes to both"}])
        for row in (say("The owner said Yes to both."), tool_result, user("Yes to both", isMeta=True),
                    user("<local-command-stdout>Yes to both</local-command-stdout>"),
                    user("<system-reminder>Yes to both</system-reminder>"), user("Yes to bothering")):
            with self.subTest(row=row):
                out = self.fire([ROUTER, self.records(), self.present(), row], "Edit", {"file_path": self.code})
                self.assertEqual(out["permissionDecision"], "deny")
                self.assertIn("Yes to both", out["permissionDecisionReason"])

    def test_an_ask_user_question_answer_counts_but_its_question_text_does_not(self):
        # The owner approved this audit's plan by picking "Yes to both" in AskUserQuestion: the host stores the choice
        # in toolUseResult.answers. The question text and the options are the agent's words.
        self.task(TASK, APPROVED)
        ask = tool("AskUserQuestion", questions=[{"question": "Approve? Yes to both?", "options": [{"label": "Yes to both"}]}])
        ask["message"]["content"][0]["id"] = "ask1"
        def answer(choice, tool_use_id="ask1"):
            return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tool_use_id,
                    "content": f'The user answered: "Approve? Yes to both?"="{choice}"'}]},
                    "toolUseResult": {"questions": [], "answers": {"Approve? Yes to both?": choice}}}
        shown = [ROUTER, self.records(), self.present(), ask]
        self.assertIsNone(self.decision(shown + [answer("Yes to both")], "Edit", {"file_path": self.code}))
        self.assertIsNone(self.decision(shown + [answer("Yes to both (Recommended)")], "Edit", {"file_path": self.code}))
        self.assertEqual(self.decision(shown + [answer("No, change it")], "Edit", {"file_path": self.code}), "deny")
        bash = tool("Bash", command="echo")
        bash["message"]["content"][0]["id"] = "b1"
        self.assertEqual(self.decision([ROUTER, self.records(), self.present(), bash, answer("Yes to both", "b1")], "Edit",
                                       {"file_path": self.code}), "deny")
        # A subagent's hand-back and a task notification arrive as user entries, but they are model output.
        for origin in ({"kind": "peer", "from": "a1"}, {"kind": "task-notification"}):
            with self.subTest(origin=origin):
                rows = [ROUTER, self.records(), self.present(), user("Yes to both", origin=origin)]
                self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")
        self.assertIsNone(self.decision([ROUTER, self.records(), self.present(), user("Yes to both", origin={"kind": "human"})], "Edit",
                                        {"file_path": self.code}))

    # E2: chat text is not a lightweight record

    def test_chat_text_never_grants_lightweight(self):
        self.task(TASK, "- Approval: not approved")
        for text in ("This is NOT a lightweight edit.", "Lightweight edit: a typo in a code comment."):
            with self.subTest(text=text):
                rows = [ROUTER, say(text), self.records()]
                self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")

    # E3 and changed scope: another task's approval does not carry over

    def test_a_new_task_does_not_inherit_an_old_tasks_approval(self):
        self.task("2026-11-01-old", APPROVED)
        self.task(TASK, "- Approval: not approved; revision r1 proposed")
        rows = [ROUTER] + self.approval("Yes to both", "2026-11-01-old") + [skill("workflow-axa:workflow-execute")]
        self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))
        rows += [user("Now also add an export button"), skill("workflow-axa:workflow-clarify"), self.records(TASK)]
        out = self.fire(rows, "Edit", {"file_path": self.code})
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn(TASK, out["permissionDecisionReason"])
        self.assertEqual(self.decision(rows, "Bash", {"command": "git push"}), "deny")

    def test_the_task_is_resolved_in_the_edited_files_worktree(self):
        self.task(TASK, APPROVED)
        other = self.base / "repo-wt"  # a linked worktree of the same repository, outside the cwd
        (self.repo / ".git" / "worktrees" / "wt").mkdir(parents=True)
        other.mkdir()
        (other / ".git").write_text(f"gitdir: {self.repo / '.git' / 'worktrees' / 'wt'}\n", encoding="utf-8")
        rows = [ROUTER] + self.approval("Yes to both")
        self.assertEqual(self.decision(rows, "Write", {"file_path": str(other / "docs/plans/new/PLAN.md")}), "deny")
        target = {"file_path": str(other / "src" / "a.ts")}
        self.assertEqual(self.decision(rows, "Edit", target), "deny")  # that worktree has no such task
        self.task(TASK, APPROVED, root=other)
        self.assertEqual(self.decision(rows, "Edit", target), "deny")  # copying records never transfers consent
        unrelated = self.base / "elsewhere"
        (unrelated / ".git").mkdir(parents=True)
        self.assertIsNone(self.decision(rows[:1], "Edit", {"file_path": str(unrelated / "x.ts")}))  # not this project

    def test_one_task_across_repositories_uses_the_repository_holding_its_records(self):
        # Kit run 7: the plan lives in Core; the session's cwd moved into a client repository, whose approved
        # edits were refused because that repository holds no copy of the task records.
        self.task(TASK, APPROVED)
        client = self.base / "client"
        (client / ".git").mkdir(parents=True)
        rows = [ROUTER] + self.approval("Yes to both")
        target = {"file_path": str(client / "src" / "a.ts")}
        self.assertIsNone(self.decision(rows, "Edit", target, cwd=client))
        self.assertEqual(self.decision(rows, "Bash", {"command": "git push"}, cwd=client), None)
        # Without approval the borrowed plan blocks just the same.
        self.task(TASK, "- Approval: not approved")
        self.assertEqual(self.decision(rows, "Edit", target, cwd=client), "deny")

    def test_a_report_named_relative_to_the_current_task_counts_as_presented(self):
        # Kit run 8: the plan was named as `reviews/plan-r1.html`; the owner's approval was refused.
        folder = self.task(TASK, APPROVED)
        rel = f"docs/plans/{TASK}/reviews/plan-r1.html"
        digest = sha(folder / "reviews" / "plan-r1.html")

        def rows_for(named):
            return [ROUTER, self.records(),
                    hook_context("PostToolUse", f"workflow-axa report fingerprint: {rel} sha256={digest}"),  # rendered
                    say(f"Plan report: {named}. Approve?"), user("Yes to both"),
                    hook_context("UserPromptSubmit", f"workflow-axa report at owner reply: {rel} sha256={digest}")]
        self.assertIsNone(self.decision(rows_for("reviews/plan-r1.html"), "Edit", {"file_path": self.code}, hooks=False))
        # A bare name that is not in the current task's folder presents nothing.
        self.assertEqual(self.decision(rows_for("reviews/plan-r9.html"), "Edit", {"file_path": self.code}, hooks=False),
                         "deny")

    # E4: shell writes, judged per written path

    def test_shell_writes_into_project_files_are_gated(self):
        self.task(TASK, "- Approval: not approved")
        rows = [ROUTER, self.records()]
        spaced = self.base / "path with spaces"
        (spaced / ".git").mkdir(parents=True)
        commands = ("echo x > src/a.ts", "echo x >> src/a.ts", "echo x>src/a.ts", "cat > src/a.ts <<'EOF'\nx\nEOF",
                    "echo x | tee src/a.ts", "cp /tmp/x src/a.ts", "mv src/a.ts /tmp/a.ts", "rm -rf src",
                    "node -e \"require('fs').writeFileSync('src/a.ts', 'x')\"",
                    "python -c \"open('src/a.ts', 'w').write('x')\"",
                    "git apply fix.diff", "git checkout -- src/a.ts", "git checkout HEAD~1 -- src/a.ts",
                    "git restore src/a.ts", "git reset --hard", "git cherry-pick abc123", "git rebase main",
                    "git stash pop", "git clean -fd", "git merge feature", "git -c alias.x='!rm -rf src' x",
                    f'git -C "{spaced}" commit -m x',
                    f"echo x > src/a.ts # docs/plans/{TASK}/", f"echo x > src/a.ts; echo y > docs/plans/{TASK}/n.md",
                    f"echo x > docs/plans/{TASK}/../../../src/a.ts", f"cd docs/plans/{TASK} && echo x > ../../../src/a.ts",
                    f"cd docs/plans/{TASK} && sed -i 's/a/b/' ../../../src/a.ts",
                    "git switch main", "git stash", "git stash push -m wip", "git branch -D old",
                    "git worktree add ../wt feature")
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(self.decision(rows, "Bash", {"command": command}), "deny")
        for command in ("echo x > C:/Users/x/AppData/Local/Temp/s.txt", "cd src && cat a.ts",
                        f"cd src && echo x > ../docs/plans/{TASK}/n.md", "git checkout main", "git branch -a",
                        "git stash list", "git worktree list", "git branch -d old"):
            with self.subTest(command=command):
                self.assertIsNone(self.decision(rows, "Bash", {"command": command}))

    # E6: the PowerShell tool and MCP write tools are judged too

    def test_powershell_and_mcp_writes_are_gated(self):
        self.task(TASK, "- Approval: not approved")
        rows = [ROUTER, self.records()]
        for command in ("Set-Content -Path src/a.ts -Value x", "'x' | Out-File src/a.ts", "Add-Content src/a.ts 'x'",
                        "New-Item -ItemType File src/new.ts", "Remove-Item -Recurse -Force src",
                        "Copy-Item C:/tmp/x -Destination src/a.ts", "Move-Item src/a.ts src/b.ts",
                        "[IO.File]::WriteAllText('src/a.ts', 'x')", "git push origin main",
                        f'git -C "{self.repo}" reset --hard'):
            with self.subTest(command=command):
                self.assertEqual(self.decision(rows, "PowerShell", {"command": command}), "deny")
        self.assertEqual(self.decision(rows, "mcp__UnityMCP__create_script", {"path": "Assets/Scripts/X.cs"}), "deny")
        self.assertEqual(self.decision(rows, "mcp__trello__trelloWriteCard", {"name": "x"}), "deny")
        self.assertIsNone(self.decision(rows, "mcp__trello__trelloReadCard", {"id": "x"}))
        self.assertIsNone(self.decision(rows, "mcp__x__edit_file", {"path": f"docs/plans/{TASK}/x.md"}))

    # Review of T1: consent must be the user's whole answer, after the plan, for this task

    def test_partial_or_refused_quotes_are_not_consent(self):
        cases = (('"approve this plan"', "No, I do not approve this plan yet"),
                 ('"not yet"', "not yet"), ('"approve this plan"', "I do approve this plan now"),
                 ('"go ahead now"', "Please do not go ahead now"), ('"Yes to both"', "I said earlier: yes to both"))
        for quote, message in cases:
            with self.subTest(quote=quote, message=message):
                self.task(TASK, f"- Approval: revision r1 approved by the owner: {quote}")
                rows = [ROUTER] + self.approval(message)
                self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")
        self.task(TASK, '- Approval: revision r1 approved by the owner: "No changes needed, go ahead"')
        self.assertIsNone(self.decision([ROUTER] + self.approval("No changes needed, go ahead."), "Edit",
                                        {"file_path": self.code}))  # a refusal word is fine when the whole message matches

    def test_installs_and_downloading_npx_need_the_owner(self):
        # Loop w7 (Altinstar): `npx vitest` in a worktree without node_modules fetched vitest from the registry.
        rows = [ROUTER, user("fix it")]
        for command in ("npx vitest run src/x.test.ts", "npm ci", "npm install left-pad", "yarn add zod",
                        "pnpm add zod", "pip install requests", "cd frontend && npm i"):
            with self.subTest(command=command):
                self.assertEqual(self.decision(rows, "Bash", {"command": command}), "deny")
        bin_dir = self.repo / "node_modules" / ".bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        (bin_dir / "vitest").write_text("", encoding="utf-8")
        self.assertIsNone(self.decision(rows, "Bash", {"command": "npx vitest run src/x.test.ts"}))
        self.assertIsNone(self.decision(rows, "Bash", {"command": "npm test"}))
        allowed = [ROUTER, user("You may run npm ci in this worktree.")]
        self.assertIsNone(self.decision(allowed, "Bash", {"command": "npm ci"}))

    def test_the_install_guard_uses_the_gates_own_activation(self):
        # Whole-feature review: "/workflow" anywhere in the transcript (skill lists, pasted CLAUDE.md) counted as a
        # workflow session, so 30 of 60 real non-workflow transcripts would have blocked npm install.
        pasted = [user("<system-reminder>\n/workflow is listed here\nworkflow-axa:workflow too\n</system-reminder>\nfix the build"),
                  user("Contents of CLAUDE.md: use /workflow for features", isMeta=True),
                  say("I could use /workflow-axa:workflow for this.")]
        for command in ("npm ci", "npx vitest run"):
            with self.subTest(command=command):
                self.assertIsNone(self.decision(pasted, "Bash", {"command": command}))
        self.assertEqual(self.decision(pasted + [ROUTER], "Bash", {"command": "npm ci"}), "deny")

    def test_install_permission_comes_from_the_users_words_around_install(self):
        allowed = ("install it, no need to ask", "You may run npm ci. No other changes.",
                   "Yes, installing is fine")
        for words in allowed:
            with self.subTest(words=words):
                self.assertIsNone(self.decision([ROUTER, user(words)], "Bash", {"command": "npm ci"}))
        refused = (user("Fix the tests. Do not install anything."), user("never run npm ci here"),
                   user("You may run npm ci", origin={"kind": "task-notification"}),
                   user("<local-command-stdout>npm install done</local-command-stdout>"),
                   user([{"type": "tool_result", "tool_use_id": "t", "content": "you may install"}]))
        for row in refused:
            with self.subTest(row=row):
                self.assertEqual(self.decision([ROUTER, user("fix it"), row], "Bash", {"command": "npm ci"}), "deny")
        ask = tool("AskUserQuestion", questions=[{"question": "Install?", "options": [{"label": "Yes, install them"}]}])
        ask["message"]["content"][0]["id"] = "ask1"
        answer = {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "ask1",
                  "content": "answered"}]}, "toolUseResult": {"questions": [], "answers": {"Install?": "Yes, install them"}}}
        self.assertIsNone(self.decision([ROUTER, user("fix it"), ask, answer], "Bash", {"command": "npm ci"}))

    def test_more_install_and_download_forms_are_guarded(self):
        rows = [ROUTER, user("fix it")]
        for command in ("pnpm dlx create-vite", "npm exec vitest", "yarn dlx sv", "bunx vitest", "composer install",
                        "py -m pip install requests", "npx @scope/pkg@1.2 run"):
            with self.subTest(command=command):
                self.assertEqual(self.decision(rows, "Bash", {"command": command}), "deny")
        bin_dir = self.repo / "node_modules" / ".bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        (bin_dir / "pkg").write_text("", encoding="utf-8")
        (bin_dir / "vitest").write_text("", encoding="utf-8")
        for command in ("npx @scope/pkg@1.2 run", "npx pkg@latest", "npm exec -- vitest", "bunx vitest"):
            with self.subTest(command=command):
                self.assertIsNone(self.decision(rows, "Bash", {"command": command}))

    def test_an_approval_may_record_the_users_explicit_report_waiver(self):
        # A visible task/revision proposal plus the whole actual answer is required.
        answer = "Go ahead without the report"
        self.task(TASK, f'- Approval: revision r1 approved by the owner: "{answer}"', report=None)
        shown = [ROUTER, self.records(), skill("workflow-axa:workflow-specify"),
                 say(f"Plan revision r1 for docs/plans/{TASK}/: update src/a.ts only. Approve?")]
        self.assertIsNone(self.decision(shown + [user(answer)], "Edit", {"file_path": self.code}))
        self.assertEqual(self.decision(shown + [user("fix it")], "Edit", {"file_path": self.code}), "deny")
        self.assertEqual(self.decision(shown[:-1] + [user(answer)], "Edit", {"file_path": self.code}), "deny")
        self.task(TASK, '- Approval: revision r1 approved, no report: "Yes to both"', report=None)
        out = self.fire(shown + [user("Yes to both")], "Edit", {"file_path": self.code})
        self.assertIn("no plan report", out["permissionDecisionReason"])

    def test_a_report_at_the_task_folder_root_counts(self):
        # Loop w6 (Altinstar): the project keeps review-r1.html in the task folder itself, not in reviews/.
        folder = self.repo / "docs/plans" / TASK
        self.task(TASK, '- Approval: revision r1 approved by the owner: "Yes to both" (report `review-r1.html`)')
        for old in (folder / "reviews").glob("*.html"):
            old.unlink()
        (folder / "review-r1.html").write_text("<!DOCTYPE html>", encoding="utf-8")
        rows = [ROUTER, self.records(), say(f"Plan report: {folder / 'review-r1.html'}. Approve?"), user("Yes to both")]
        self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))

    def test_a_refusal_word_later_in_an_approving_message_does_not_void_it(self):
        # Loop w5 (Mulcol): "Approved. (c): skip the checks and report them as not run." was refused for its "not".
        self.task(TASK, '- Approval: revision r1 approved by the owner: "Approved. (c): skip the checks and report them as not run."')
        rows = [ROUTER] + self.approval("Approved. (c): skip the checks and report them as not run.")
        self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))
        self.task(TASK, '- Approval: revision r1 approved by the owner: "No, I do not"')
        rows = [ROUTER] + self.approval("No, I do not approve this plan yet.")
        self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")

    def test_the_answer_must_follow_the_plan_presentation(self):
        self.task(TASK, APPROVED)
        rows = [ROUTER, self.records(), user("Yes to both"), self.present()]
        self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")
        loaded = [ROUTER, self.records(), skill("workflow-axa:workflow-specify"), user("Yes to both")]
        self.assertEqual(self.decision(loaded, "Edit", {"file_path": self.code}), "deny")

    def test_another_tasks_earlier_session_does_not_count(self):
        self.task(TASK, APPROVED)
        other = [self.records("2026-11-01-other"), self.present("2026-11-01-other"), user("Yes to both")]
        self.session(self.sessions / "earlier.jsonl", other)
        rows = [ROUTER, user(f"continue docs/plans/{TASK}")]
        self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")

    def test_ide_context_text_is_not_the_users_words(self):
        self.task(TASK, APPROVED)
        for said in (user("<ide_selection>Yes to both</ide_selection>"),
                     user([{"type": "text", "text": "<ide_opened_file>Yes to both</ide_opened_file>"}])):
            with self.subTest(said=said):
                rows = [ROUTER, self.records(), self.present(), said]
                self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")
        opened = user([{"type": "text", "text": "<ide_opened_file>The user opened src/a.ts</ide_opened_file>"},
                       {"type": "text", "text": "Yes to both"}])
        self.assertIsNone(self.decision([ROUTER, self.records(), self.present(), opened], "Edit", {"file_path": self.code}))

    def test_a_later_revision_anywhere_in_the_checkpoint_voids_the_approval(self):
        for line in ("- Revision: r2 adds an export button", "- Agreement: revision r2 agreed by the owner",
                     "- Status: r2 drafted, not approved"):
            with self.subTest(line=line):
                self.task(TASK, APPROVED, line)
                self.assertEqual(self.decision([ROUTER] + self.approval("Yes to both"), "Edit",
                                               {"file_path": self.code}), "deny")
        self.task(TASK, APPROVED, "- Fixture: r22-short replay")  # a fixture name is not a revision
        self.assertIsNone(self.decision([ROUTER] + self.approval("Yes to both"), "Edit", {"file_path": self.code}))

    def test_only_written_task_paths_switch_the_task(self):
        self.task(TASK, APPROVED)
        rows = [ROUTER] + self.approval("Yes to both")
        looked = rows + [tool("Bash", command="ls docs/plans/2026-11-02-other && mkdir -p /tmp/x")]
        self.assertIsNone(self.decision(looked, "Edit", {"file_path": self.code}))
        made = rows + [tool("Bash", command="mkdir -p docs/plans/2026-11-02-other")]
        self.assertEqual(self.decision(made, "Edit", {"file_path": self.code}), "deny")

    def test_a_task_switch_after_the_last_user_message_is_stopped(self):
        self.task(TASK, APPROVED)
        self.task("2026-11-02-other", "- Approval: not approved")
        rows = [ROUTER] + self.approval("Yes to both") + [self.records("2026-11-02-other")]
        out = self.fire(rows, "Edit", {"file_path": self.code})
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("changed to", out["permissionDecisionReason"])
        self.assertIsNone(self.decision(rows + [user(f"Yes, this is docs/plans/{TASK}")], "Edit", {"file_path": self.code}))
        # Putten: a note in another task's records followed by this task's records again is no switch.
        self.assertIsNone(self.decision(rows + [self.records(TASK)], "Edit", {"file_path": self.code}))

    def test_a_whole_read_of_the_router_skill_activates_the_gate(self):
        router = str(ROOT / "skills/workflow/SKILL.md")
        self.assertEqual(self.decision([tool("Read", file_path=router)], "Edit", {"file_path": self.code}), "deny")
        self.assertIsNone(self.decision([tool("Read", file_path=router, limit=20)], "Edit", {"file_path": self.code}))

    def test_inline_code_writing_task_records_is_free_and_unknown_targets_are_named(self):
        # Live run w1 (Altinstar): node -e writing the task's own PLAN.md through a shell variable was denied.
        self.task(TASK, "- Approval: not approved")
        rows = [ROUTER, self.records()]
        for command in (f"cd {self.repo}; f=docs/plans/{TASK}/PLAN.md; node -e \"require('fs').writeFileSync('$f', 'x')\"",
                        f"python -c \"open('docs/plans/{TASK}/PLAN.md', 'w').write('x')\""):
            with self.subTest(command=command):
                self.assertIsNone(self.decision(rows, "Bash", {"command": command}))
        self.assertIsNone(self.decision(rows, "PowerShell", {"command": f"$f = 'docs/plans/{TASK}/x.md'; Set-Content $f y"}))
        out = self.fire(rows, "Bash", {"command": "node -e \"require('fs').writeFileSync(process.argv[1], 'x')\" a"})
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("could not tell which file", out["permissionDecisionReason"])
        self.assertIn("record.py", out["permissionDecisionReason"])

    def test_record_writes_after_cd_into_a_variable_resolve_to_the_task_folder(self):
        # rc3 trial L6: `cd "$R"` with R set in the same command was not expanded, so record.py writing the task's
        # own PLAN.md looked like a code write and was denied before approval.
        self.task(TASK, "- Approval: not approved; revision r1 proposed")
        rows = [ROUTER, skill("workflow-axa:workflow-specify"), self.records()]
        tool_dir = "D:/w/skills"
        record = f'R="{self.repo.as_posix()}"; W="{tool_dir}"; T="docs/plans/{TASK}"; cd "$R"; '
        for command in (record + 'python -X utf8 -I "$W/workflow/scripts/record.py" set-line "$T/PLAN.md" "- a:" "b"',
                        record + 'echo x > "$T/notes.md"',
                        f'cd "{self.repo.as_posix()}"; python -X utf8 -I {tool_dir}/record.py set-line docs/plans/{TASK}/TODO.md a b'):
            with self.subTest(command=command):
                self.assertIsNone(self.fire(rows, "Bash", {"command": command}, cwd=self.base))
        # The resolved folder is still judged: code there, or a docs/plans folder that is not the project's, needs approval.
        for command in (record + 'echo x > src/a.ts',
                        f'R="{self.repo.as_posix()}/src"; cd "$R"; python -X utf8 -I {tool_dir}/record.py set-line docs/plans/{TASK}/PLAN.md a b'):
            with self.subTest(command=command):
                self.assertEqual(self.decision(rows, "Bash", {"command": command}, cwd=self.base), "deny")

    def test_writes_relative_to_an_unresolved_variable_folder_need_an_explicit_path(self):
        # A folder named by a variable set outside the command is not guessed, record or not.
        self.task(TASK, "- Approval: not approved; revision r1 proposed")
        rows = [ROUTER, self.records()]
        for command in (f'cd "$REPO"; python -X utf8 -I D:/w/record.py set-line docs/plans/{TASK}/PLAN.md a b',
                        'cd "$REPO"; echo x > src/a.ts',
                        'cd "$REPO"; cd sub; echo x > a.ts',
                        'cd "$REPO" && git commit -m x',
                        'cd "$REPO"; bash -c "echo x > a.ts"'):
            with self.subTest(command=command):
                out = self.fire(rows, "Bash", {"command": command})
                self.assertEqual(out["permissionDecision"], "deny")
                self.assertIn("explicit path", out["permissionDecisionReason"])
        # Absolute targets after it are judged as usual, and nothing changes once the task is approved... except the
        # unresolved folder, which still needs an explicit path.
        record = self.repo / "docs/plans" / TASK / "PLAN.md"
        self.assertIsNone(self.fire(rows, "Bash", {"command": f'cd "$REPO"; echo x > "{record.as_posix()}"'}))
        self.assertEqual(self.decision(self.approved_rows(), "Bash", {"command": 'cd "$REPO"; echo x > src/a.ts'}), "deny")

    def test_a_crash_inside_the_gate_blocks_edit_tools_only(self):
        self.assertEqual(self.decision([ROUTER], "Edit", ["not", "a", "dict"]), "deny")
        self.assertIsNone(self.fire([ROUTER], "Read", ["not", "a", "dict"]))

    def test_an_approval_needs_the_html_plan_report(self):
        # Live rounds w2/w3 (Mulcol, Altinstar): an Approval line was written and answered without workflow-specify,
        # so no TODO and no HTML plan report existed, and code was edited under it.
        rows = [ROUTER] + self.approval("Yes to both")
        folder = self.task(TASK, APPROVED, report=None)
        out = self.fire(rows, "Edit", {"file_path": self.code})
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("no plan report", out["permissionDecisionReason"])
        self.assertIn("Lightweight edit", out["permissionDecisionReason"])
        self.assertEqual(self.decision(rows, "Bash", {"command": "git push"}), "deny")
        self.task(TASK, APPROVED, report="plan-r2.html")  # a report, but not the one the Approval line names
        self.assertEqual(self.decision(rows, "Edit", {"file_path": self.code}), "deny")
        (folder / "reviews" / "plan-r1.html").write_text("<!DOCTYPE html>", encoding="utf-8")
        self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))

    # Putten (Hooqd, 2026-11-07): the owner approved the same plan four or five times before one commit went through.

    def test_putten_a_message_typed_while_the_agent_works_counts_as_the_owners_answer(self):
        # "approved, no report" was typed mid-turn; the host recorded it as a queued_command attachment, not a user row.
        self.task(TASK, APPROVED)
        shown = [ROUTER, self.records(), self.present()]
        self.assertIsNone(self.decision(shown + [queued("Yes to both")], "Edit", {"file_path": self.code}))
        # The same words from a subagent, a task notification, a sidechain or a meta entry are not the owner's.
        for row in (queued("Yes to both", kind="peer"), queued("Yes to both", kind="task-notification"),
                    queued("Yes to both", kind=None), queued("Yes to both", isSidechain=True),
                    queued("Yes to both", isMeta=True), queued("<task-notification>Yes to both</task-notification>")):
            with self.subTest(row=row):
                self.assertEqual(self.decision(shown + [row], "Edit", {"file_path": self.code}), "deny")
        # A queued answer before the plan was shown still does not count, and a queued stop still stops.
        self.assertEqual(self.decision([ROUTER, self.records(), queued("Yes to both"), self.present()], "Edit",
                                       {"file_path": self.code}), "deny")
        out = self.fire(shown + [user("Yes to both"), queued("stop")], "Edit", {"file_path": self.code})
        self.assertIn("stopped", out["permissionDecisionReason"])

    def test_putten_a_bold_or_code_task_path_still_presents_the_plan(self):
        # The plan was shown as "**Plan r1 for docs/plans/<task>**"; the asterisks hid the task path from the gate.
        self.task(TASK, '- Approval (gate two): r1 approved, no plan report by the owner\'s choice: "approved, no report"',
                  report=None)
        for text in (f"**Plan r1 for docs/plans/{TASK}** (no HTML report, as you chose). Approve?",
                     f"Plan r1 for *docs/plans/{TASK}*, approve?", f"Plan r1 for `docs/plans/{TASK}`, approve?",
                     f"Plan r1 for __docs/plans/{TASK}__, approve?"):
            with self.subTest(text=text):
                rows = [ROUTER, self.records(), say(text), user("approved, no report")]
                self.assertIsNone(self.decision(rows, "Bash", {"command": "git commit -m x"}))
        # A bold report path presents the report as well.
        self.task(TASK, APPROVED)
        report = self.repo / "docs/plans" / TASK / "reviews/plan-r1.html"
        rows = [ROUTER, self.records(), say(f"Plan report: **{report}**. Approve?"), user("Yes to both")]
        self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))
        # Emphasis does not create a presentation that was never made.
        self.task(TASK, '- Approval (gate two): r1 approved, no report: "approved, no report"', report=None)
        rows = [ROUTER, self.records(), say(f"**docs/plans/{TASK}** is ready"), user("approved, no report")]
        self.assertEqual(self.decision(rows, "Bash", {"command": "git commit -m x"}), "deny")

    def test_putten_a_no_report_typo_still_declines_the_report(self):
        # "approved, no repor" was the owner's whole answer; the gate read it as no answer at all.
        shown = [ROUTER, self.records(), say(f"Plan r1 for docs/plans/{TASK}, update src/a.ts only. Approve?")]
        for answer in ("approved, no repor", "approved, no repo", "approved, no reports"):
            with self.subTest(answer=answer):
                self.task(TASK, f'- Approval (gate two): r1 approved, no report: "{answer}"', report=None)
                self.assertIsNone(self.decision(shown + [user(answer)], "Edit", {"file_path": self.code}))
        # Nothing broader: other words after "no" do not decline the report.
        for answer in ("approved, no repository changes", "approved, no rep", "approved, nothing else"):
            with self.subTest(answer=answer):
                self.task(TASK, f'- Approval (gate two): r1 approved, no report: "{answer}"', report=None)
                self.assertEqual(self.decision(shown + [user(answer)], "Edit", {"file_path": self.code}), "deny")

    def test_putten_record_helper_through_a_script_variable_switches_the_task(self):
        # The agent ran `R=".../record.py"; python -X utf8 -I "$R" batch docs/plans/<task>/PLAN.md -`. The gate did not
        # see that record write, so the current task never moved back; the owner's "go" could not help and they had to
        # type the task name.
        other = "2026-11-07-remote-board-screenshot"
        self.task(TASK, "- Lightweight edit: src/a.ts — log the logo sizes", report=None)
        self.task(other, "- Approval (gate two): not yet", report=None)
        script = 'R="C:/x/workflow/scripts/record.py"; '
        rows = [ROUTER, self.records(TASK), user("do both"), self.records(other),
                user("remove the screenshot for now, finish the logo logging"),
                tool("Bash", command=script + f'python -X utf8 -I "$R" set-line docs/plans/{other}/PLAN.md "- Next:" "- Next: paused"; '
                     + f'python -X utf8 -I "$R" batch "docs/plans/{TASK}/PLAN.md" -')]
        out = self.fire(rows, "Edit", {"file_path": self.code})
        self.assertIn(f"changed to {TASK}", out["permissionDecisionReason"])
        self.assertIsNone(self.decision(rows + [user("go")], "Edit", {"file_path": self.code}))

    def test_putten_a_handoff_note_to_another_task_is_not_a_task_switch(self):
        # Hooqd line 3435: one command wrote a pause note into the screenshot task, then the Putten checkpoint. The note
        # quoted the owner as `\"let's ...\"`, the gate lost the Putten write, and the screenshot task became current.
        other = "2026-11-07-remote-board-screenshot"
        self.task(TASK, "- Lightweight edit: src/a.ts — log the logo sizes", report=None)
        self.task(other, "- Approval (gate two): not yet", report=None)
        record = 'python -X utf8 -I "C:/x/workflow/scripts/record.py" set-line '
        rows = [ROUTER, self.records(TASK), user("let's do 1 and 2"), self.records(other), user("only for us admins"),
                self.records(TASK), user("let's for now remove screenshot, finish the logo fix"),
                tool("Bash", command=record + f'docs/plans/{other}/PLAN.md "- Updated:" "- Updated: paused by the owner '
                     '(user: \\"let\'s for now remove screenshot\\")"; ' + record + f'docs/plans/{TASK}/PLAN.md "- Next:" "- Next: x"')]
        self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))
        # A note into the other task alone does switch; the block says how to switch back without asking again.
        out = self.fire(rows[:-1] + [self.records(other)], "Edit", {"file_path": self.code})["permissionDecisionReason"]
        self.assertIn(f"changed to {other}", out)
        self.assertIn(f"write a record of {TASK}", out)

    def test_putten_a_handoff_note_to_a_paused_task_keeps_the_current_task(self):
        # Updating the paused task's FINDINGS must not make it current again (and stop the next edit).
        old = "2026-11-05-board-fit"
        self.task(old, "- Approval (gate two): not yet", report=None)
        self.task(TASK, "- Lightweight edit: src/a.ts — log the logo sizes", report=None)
        script = 'python -X utf8 -I "C:/x/workflow/scripts/record.py" append '
        rows = [ROUTER, self.records(old), user("stop"), user(f"work on docs/plans/{TASK} instead"),
                tool("Bash", command=script + f'docs/plans/{old}/FINDINGS.md "- handoff: paused by the owner"')]
        self.assertIsNone(self.decision(rows, "Edit", {"file_path": self.code}))
        edit = tool("Write", file_path=str(self.repo / "docs/plans" / old / "FINDINGS.md"), content="x")
        self.assertIsNone(self.decision(rows[:-1] + [edit], "Edit", {"file_path": self.code}))
        # A task that is not paused still switches, and that switch still needs the owner's word.
        rows = [ROUTER, self.records(old), user(f"work on docs/plans/{TASK} instead"), self.records(old)]
        self.assertIn(f"changed to {old}", self.fire(rows, "Edit", {"file_path": self.code})["permissionDecisionReason"])
        # Once the owner resumes the paused task, writing its records makes it current as before.
        rows = [ROUTER, self.records(old), user("stop"), user("continue"), user(f"work on docs/plans/{TASK} first"),
                tool("Bash", command=script + f'docs/plans/{old}/FINDINGS.md "- note"')]
        self.assertIn(f"changed to {old}", self.fire(rows, "Edit", {"file_path": self.code})["permissionDecisionReason"])

    def git_repo(self):
        repo = self.base / "gitrepo"
        repo.mkdir()

        def run(*args):
            subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)

        run("init", "-q")
        run("config", "user.email", "t@example.invalid")
        run("config", "user.name", "t")
        (repo / "src").mkdir()
        (repo / "src/a.ts").write_text("a\n", encoding="utf-8")
        (repo / "src/b.ts").write_text("b\n", encoding="utf-8")
        run("add", "-A")
        run("commit", "-q", "-m", "base")
        return repo

    def test_putten_owner_asked_commit_of_a_lightweight_edit_is_allowed(self):
        # The Lightweight edit line allowed the edits, but `git commit` of those same files needed full approval.
        repo = self.git_repo()
        self.task(TASK, "- Lightweight edit: src/a.ts — log the logo sizes", root=repo, report=None)
        (repo / "src/a.ts").write_text("changed\n", encoding="utf-8")
        records = tool("Write", file_path=str(repo / "docs/plans" / TASK / "TODO.md"), content="x")
        rows = [ROUTER, records]
        commit = {"command": f'cd "{repo.as_posix()}" && git add src/a.ts docs/plans && git commit -m "log logo sizes"'}
        for words in ("yes lmk when done you can push commit merge so i can run jenkins after", "commit it",
                      "don't push yet, just commit"):
            with self.subTest(words=words):
                self.assertIsNone(self.decision(rows + [user(words)], "Bash", commit, cwd=repo))
                self.assertIsNone(self.decision(rows + [queued(words)], "Bash", commit, cwd=repo))
        # The owner must ask for the commit in their latest message.
        for words in ("looks good", "do not commit", "don't commit yet", "never commit this"):
            with self.subTest(words=words):
                out = self.fire(rows + [user(words)], "Bash", commit, cwd=repo)
                self.assertEqual(out["permissionDecision"], "deny")
                self.assertIn("latest message", out["permissionDecisionReason"])
        asked = rows + [user("commit and push")]
        # Push, amend and other git writes keep the full gate.
        for command in ("git push origin master", "git commit -m x && git push", "git commit --amend -m x", "git merge x",
                        "git reset --hard"):
            with self.subTest(command=command):
                self.assertEqual(self.decision(asked, "Bash", {"command": f'cd "{repo.as_posix()}" && {command}'},
                                               cwd=repo), "deny")
        # Only the recorded lightweight files (and task records) may be changed.
        (repo / "src/b.ts").write_text("changed\n", encoding="utf-8")
        out = self.fire(asked, "Bash", commit, cwd=repo)
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("src/b.ts", out["permissionDecisionReason"])
        (repo / "src/b.ts").write_text("b\n", encoding="utf-8")
        (repo / "src/new.ts").write_text("new\n", encoding="utf-8")  # untracked counts as changed
        self.assertIn("src/new.ts", self.fire(asked, "Bash", commit, cwd=repo)["permissionDecisionReason"])

    def test_putten_record_problems_say_what_to_fix_in_the_record(self):
        # Blocks caused by how the agent wrote the record must say what to fix, so the owner is not asked again.
        answer = "approved, no report. tell me than after what has been done. more logs right?"
        shown = [ROUTER, self.records(), say(f"Plan r1 for docs/plans/{TASK}, update src/a.ts only. Approve?"), user(answer)]
        self.task(TASK, f'- Approval (gate two): logo logging, no plan report by the owner\'s choice: "{answer}"', report=None)
        out = self.fire(shown, "Edit", {"file_path": self.code})["permissionDecisionReason"]
        self.assertIn("outside the quotes", out)
        self.assertIn("do not ask the owner again", out)
        # Quoting only the start of the message: the gate names the whole message to quote.
        self.task(TASK, '- Approval (gate two): r1 approved, no report: "approved, no report"', report=None)
        out = self.fire(shown, "Edit", {"file_path": self.code})["permissionDecisionReason"]
        self.assertIn("whole message", out)
        self.assertIn("tell me than after what has been done", out)
        self.assertIn("do not ask the owner again", out)
        # An answer given before the plan was shown is a missing consent, and the block says how a plan counts as shown.
        self.task(TASK, f'- Approval (gate two): r1 approved, no report: "{answer}"', report=None)
        early = [ROUTER, self.records(), user(answer), say(f"Plan r1 for docs/plans/{TASK}, approve?")]
        out = self.fire(early, "Edit", {"file_path": self.code})["permissionDecisionReason"]
        self.assertIn("before the plan", out)
        self.assertIn(f"docs/plans/{TASK}", out)
        # A Lightweight edit line that does not list the file says so instead of asking for one.
        self.task(TASK, "- Lightweight edit: src/b.ts — typo", report=None)
        out = self.fire([ROUTER, self.records()], "Edit", {"file_path": self.code})["permissionDecisionReason"]
        self.assertIn("does not list src/a.ts", out)
        # The task-switch block says how to switch so one reply from the owner is enough.
        self.task("2026-11-02-other", "- Approval: not approved")
        rows = [ROUTER, self.records(), user("x"), self.records("2026-11-02-other")]
        out = self.fire(rows, "Edit", {"file_path": self.code})["permissionDecisionReason"]
        self.assertIn("need not type the task name", out)

    # Unreadable input

    def test_an_unreadable_transcript_blocks_edit_tools_and_a_missing_path_allows(self):
        self.path.write_text("not json\n{broken", encoding="utf-8")
        event = {"tool_name": "Edit", "tool_input": {"file_path": self.code}, "transcript_path": str(self.path),
                 "cwd": str(self.repo)}
        out = run_hook(event)
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("could not be read", out["permissionDecisionReason"])
        event["tool_input"] = {"file_path": str(self.repo / "docs/plans" / TASK / "PLAN.md")}
        self.assertEqual(run_hook(event)["permissionDecision"], "deny")  # direct canonical edits fail closed
        push = dict(event, tool_name="Bash", tool_input={"command": "git push"})
        self.assertEqual(run_hook(push)["permissionDecision"], "deny")  # review: git writes too
        # Hook audit 2026-12 (R4): a shell write fails closed too; it was allowed before.
        shell = run_hook(dict(event, tool_name="Bash", tool_input={"command": "echo x > src/a.ts"}))
        self.assertEqual(shell["permissionDecision"], "deny")
        self.assertIn("could not be read", shell["permissionDecisionReason"])
        self.assertIsNone(self.fire([ROUTER], "Edit", {"file_path": self.code}, transcript=False))


DECLARE = '<!-- workflow-axa:required-read phases={phases} path="{path}" -->'
GUIDES = [tool('Read', file_path=f'D:/workflow-axa/skills/{rel}')
          for rel in ('workflow/WRITING.md', 'codebase-map/TASK-REPORT.md', 'codebase-map/FLOWCHART-DESIGN.md',
                      'workflow/WRITING-FOR-REVIEW.md')]


class RequiredReadTests(unittest.TestCase):
    """R10-R1..R3 (P69): files a project's root AGENTS.md/CLAUDE.md declare must be read completely in the current
    context before an incoming workflow-specify/-execute/-deliver Skill call or a recognised report operation."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.repo = self.base / 'repo'
        (self.repo / '.git').mkdir(parents=True)
        (self.repo / 'tests').mkdir()
        self.readme = self.repo / 'tests' / 'README.md'
        self.readme.write_text('# How to verify\n', encoding='utf-8')
        self.path = self.base / 'session.jsonl'
        self.ids = 0

    def rules(self, *lines, name='AGENTS.md'):
        (self.repo / name).write_text('# Rules\n\n' + '\n'.join(lines) + '\n', encoding='utf-8')

    def declare(self, phases='specify,execute,deliver', path='tests/README.md', name='AGENTS.md'):
        self.rules(DECLARE.format(phases=phases, path=path), name=name)

    def read(self, path, result=None, entry=None, **data):
        """A Read call and its host result: a successful complete read unless the result says otherwise."""
        self.ids += 1
        call = {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': f'r{self.ids}', 'name': 'Read',
                'input': {'file_path': str(path), **data}}]}}
        answer = user([{'type': 'tool_result', 'tool_use_id': f'r{self.ids}', 'content': 'file text',
                        **(result or {})}], **(entry or {}))
        return [call, answer]

    def fire(self, rows, tool_name='Skill', data=None, transcript=True, cwd=None):
        self.path.write_text('\n'.join(json.dumps(row) for row in rows), encoding='utf-8')
        event = {'tool_name': tool_name, 'tool_input': data if data is not None else {'skill': 'workflow-specify'},
                 'cwd': str(cwd or self.repo)}
        if transcript:
            event['transcript_path'] = str(self.path)
        return run_hook(event)

    def denied(self, *args, **kwargs):
        out = self.fire(*args, **kwargs)
        self.assertIsNotNone(out, 'expected a denial')
        self.assertEqual(out['permissionDecision'], 'deny')
        return out['permissionDecisionReason']

    def test_a_declared_unread_file_stops_each_supported_phase_and_names_its_recovery(self):
        self.declare()
        for name in ('workflow-specify', 'workflow-execute', 'workflow-deliver', 'workflow-axa:workflow-execute'):
            with self.subTest(skill=name):
                reason = self.denied([ROUTER], data={'skill': name})
                self.assertIn('tests/README.md', reason)
                self.assertIn('Read', reason)
                self.assertIn('record.py', reason)
        # A direct incoming phase invocation activates the guard without the router.
        self.assertIn('tests/README.md', self.denied([say('hello')], data={'skill': 'workflow-axa:workflow-deliver'}))

    def test_a_complete_successful_read_of_the_exact_project_file_allows_the_phase(self):
        self.declare()
        self.assertIsNone(self.fire([ROUTER] + self.read(self.readme)))
        self.assertIsNone(self.fire([ROUTER] + self.read(str(self.readme).replace('/', '\\'))))
        if re.match(r'^[A-Za-z]:', str(self.readme)):  # Windows drive paths compare without case
            self.assertIsNone(self.fire([ROUTER] + self.read(str(self.readme).upper())))
        else:  # POSIX paths are case-sensitive: another spelling is another file
            self.denied([ROUTER] + self.read(str(self.readme).upper()))

    def test_failed_partial_truncated_sidechain_unanswered_and_compacted_reads_do_not_count(self):
        self.declare()
        cases = {
            'error': self.read(self.readme, {'is_error': True, 'content': 'Permission denied'}),
            'limit': self.read(self.readme, limit=5),
            'offset': self.read(self.readme, offset=3),
            'partial result': self.read(self.readme, entry={'toolUseResult': {'file': {'startLine': 1, 'numLines': 2,
                                                                                    'totalLines': 40}}}),
            'truncated': self.read(self.readme, {'content': 'Warning: output truncated'}),
            'sidechain': self.read(self.readme, entry={'isSidechain': True}),
            'no result': self.read(self.readme)[:1],
            'no id': [tool('Read', file_path=str(self.readme))],
            'compacted': self.read(self.readme) + [{'type': 'system', 'subtype': 'compact_boundary', 'content': 'x'}],
        }
        for label, rows in cases.items():
            with self.subTest(case=label):
                self.assertIn('tests/README.md', self.denied([ROUTER] + rows))
        # A read after the compaction counts again.
        self.assertIsNone(self.fire([ROUTER] + cases['compacted'] + self.read(self.readme)))

    def test_another_file_with_the_same_name_is_not_the_declared_read(self):
        self.declare()
        other = self.base / 'other' / 'tests' / 'README.md'
        other.parent.mkdir(parents=True)
        other.write_text('x', encoding='utf-8')
        for path in (other, self.repo / 'README.md', 'tests/README.md', 'D:/workflow-axa/tests/README.md'):
            with self.subTest(path=path):
                self.denied([ROUTER] + self.read(path))

    def test_declarations_in_both_root_files_form_one_deduplicated_union(self):
        (self.repo / 'docs').mkdir()
        spaced = self.repo / 'docs' / 'read me.md'
        spaced.write_text('x', encoding='utf-8')
        self.rules(DECLARE.format(phases='specify', path='tests/README.md'),
                   DECLARE.format(phases='specify,specify', path='docs/read me.md'))
        self.rules(DECLARE.format(phases='deliver,specify', path='tests/README.md'), name='CLAUDE.md')
        reason = self.denied([ROUTER])
        self.assertEqual(reason.count('tests/README.md'), 1)
        self.assertIn('docs/read me.md', reason)
        self.assertNotIn('docs/read me.md', self.denied([ROUTER], data={'skill': 'workflow-deliver'}))
        self.assertIsNone(self.fire([ROUTER], data={'skill': 'workflow-execute'}))  # not declared for execute
        self.assertIsNone(self.fire([ROUTER] + self.read(self.readme) + self.read(spaced)))
        (self.repo / 'AGENTS.md').unlink()
        self.assertIn('tests/README.md', self.denied([ROUTER]))  # CLAUDE.md alone still declares

    def test_examples_links_and_absent_rule_files_create_no_declaration(self):
        self.assertIsNone(self.fire([ROUTER]))  # neither root file exists
        self.rules('```markdown', DECLARE.format(phases='specify', path='tests/README.md'), '```',
                   '~~~', DECLARE.format(phases='specify', path='missing.md'), '~~~',
                   'Read [the test guide](tests/README.md) before verification.',
                   '`' + DECLARE.format(phases='specify', path='inline.md') + '`')
        self.assertIsNone(self.fire([ROUTER]))
        nested = self.repo / 'sub'
        nested.mkdir()
        (nested / 'AGENTS.md').write_text(DECLARE.format(phases='specify', path='tests/README.md'), encoding='utf-8')
        self.assertIsNone(self.fire([ROUTER]))  # only the project root declares

    def test_indented_fences_and_indented_code_are_examples(self):
        example = DECLARE.format(phases='specify', path='missing.md')
        self.rules('- A list item shows the syntax:', '', '    ```markdown', '    ' + example, '    ```', '',
                   '1. Another item:', '      ~~~', '      ' + example, '      ~~~', '',
                   'An indented code block:', '', '    ' + example, '', 'Done.')
        self.assertIsNone(self.fire([ROUTER]))
        self.rules('Real one:', '', DECLARE.format(phases='specify', path='tests/README.md'))
        self.assertIn('tests/README.md', self.denied([ROUTER]))

    def test_declared_targets_must_be_existing_regular_files(self):
        for path, why in (('tests/missing.md', 'does not exist'), ('tests', 'not a regular file')):
            with self.subTest(path=path):
                self.declare(path=path)
                reason = self.denied([ROUTER] + self.read(self.repo / path))
                self.assertIn('declaration', reason)
                self.assertIn(why, reason)
                self.assertNotIn('Not yet read', reason)

    def test_non_object_transcript_lines_are_skipped_not_fatal(self):
        self.declare()
        self.assertIn('tests/README.md', self.denied([[1], ROUTER, 'text', 7]))
        self.assertIsNone(self.fire([[1], ROUTER] + self.read(self.readme) + [None]))

    def test_malformed_declarations_fail_the_boundary_clearly(self):
        bad = ['phases=plan path="tests/README.md"', 'phases= path="tests/README.md"',
               'phases=specify path=tests/README.md', 'path="tests/README.md"', 'phases=specify',
               'phases=specify,,deliver path="tests/README.md"', 'phases=Specify path="tests/README.md"',
               'phases=specify path="../outside.md"', 'phases=specify path="tests/../../outside.md"',
               'phases=specify path="/etc/passwd"', 'phases=specify path="C:/x.md"',
               'phases=specify path="tests\\README.md"', 'phases=specify path="tests/*.md"',
               'phases=specify path="https://example.com/a.md"', 'phases=specify path="~/a.md"',
               'phases=specify path=""', 'phases=specify path="./tests/README.md"']
        for body in bad:
            with self.subTest(body=body):
                self.rules(f'<!-- workflow-axa:required-read {body} -->')
                reason = self.denied([ROUTER] + self.read(self.readme))
                self.assertIn('AGENTS.md', reason)
                self.assertIn('declaration', reason)
        self.rules('<!-- workflow-axa:required-read phases=plan path="x.md" -->')
        self.assertIsNone(self.fire([ROUTER], data={'skill': 'workflow-clarify'}))  # other skills unaffected

    def test_a_linked_target_outside_the_root_is_rejected(self):
        outside = self.base / 'away' / 'outside.md'
        outside.parent.mkdir()
        outside.write_text('x', encoding='utf-8')
        linked = 'tests/linked.md'
        try:
            os.symlink(outside, self.repo / linked)
        except (OSError, NotImplementedError):
            # Windows without symlink rights: a directory junction (inside this temporary folder) to outside the root.
            made = os.name == 'nt' and subprocess.run(['cmd', '/c', 'mklink', '/J', str(self.repo / 'joined'),
                                                       str(self.base / 'away')], capture_output=True).returncode == 0
            if not made:
                self.skipTest('symbolic links and junctions are unavailable here')
            linked = 'joined/outside.md'
        self.declare(path=linked)
        self.assertIn('declaration', self.denied([ROUTER] + self.read(self.repo / linked)))

    def test_an_unreadable_root_rule_file_fails_and_unreadable_transcripts_fail(self):
        (self.repo / 'CLAUDE.md').mkdir()  # exists but cannot be read as a file
        self.assertIn('CLAUDE.md', self.denied([ROUTER]))
        (self.repo / 'CLAUDE.md').rmdir()
        self.declare()
        event = {'tool_name': 'Skill', 'tool_input': {'skill': 'workflow-specify'}, 'cwd': str(self.repo)}
        self.assertIsNone(run_hook(event))  # no transcript: enforcement unavailable (SETUP.md)
        for transcript in (self.base, self.base / 'missing.jsonl'):
            with self.subTest(transcript=transcript):
                out = run_hook(dict(event, transcript_path=str(transcript)))
                self.assertEqual(out['permissionDecision'], 'deny')
                self.assertIn('transcript', out['permissionDecisionReason'])

    def test_undeclared_projects_other_skills_reads_and_helpers_are_unchanged(self):
        self.assertIsNone(self.fire([ROUTER]))
        self.declare()
        helper = ROOT / 'skills/workflow/scripts/record.py'
        for tool_name, data in (('Skill', {'skill': 'workflow-clarify'}), ('Skill', {'skill': 'workflow'}),
                                ('Skill', {'skill': 'rule-maker'}), ('Skill', {'skill': 'workflow-axa:tdd'}),
                                ('Read', {'file_path': str(self.readme)}),
                                ('Read', {'file_path': 'D:/workflow-axa/skills/workflow-specify/SKILL.md'}),
                                ('Bash', {'command': f'python -X utf8 -I "{helper.as_posix()}" append '
                                                     f'"{(self.repo / "docs/plans/t/PLAN.md").as_posix()}" -'}),
                                ('Bash', {'command': 'python render_report.py --help'})):
            with self.subTest(tool=tool_name, data=data):
                self.assertIsNone(self.fire([ROUTER, skill('workflow-specify')] + GUIDES, tool_name, data))

    def test_report_operations_check_the_loaded_phases(self):
        self.declare(phases='specify,deliver')
        for flag in ('--validate-input', '--output docs/plans/t/reviews/plan.html'):
            command = {'command': f'python -X utf8 -I render_report.py --input p.json {flag}'}
            with self.subTest(flag=flag):
                for loaded in ([skill('workflow-specify')], [skill('workflow-axa:workflow-deliver')],
                               self.read('D:/workflow-axa/skills/workflow-specify/SKILL.md')):
                    self.assertIn('tests/README.md', self.denied([ROUTER] + loaded + GUIDES, 'Bash', command))
                    self.assertIn('tests/README.md', self.denied([ROUTER] + loaded + GUIDES, 'PowerShell', command))
                    self.assertIsNone(self.fire([ROUTER] + loaded + GUIDES + self.read(self.readme), 'Bash', command))
                # Phases without a declaration, and sessions without a loaded phase, are unchanged.
                self.assertIsNone(self.fire([ROUTER, skill('workflow-execute')] + GUIDES, 'Bash', command))
                self.assertIsNone(self.fire([say('standalone rendering')], 'Bash', command))


class ControlIntentTests(unittest.TestCase):
    """Kit-preview test (rc.32): an approval after a plan-only pause was refused until "continue"."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('phase_gate_intent', HOOK)
        self.gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.gate)

    def test_plan_only_request_pauses(self):
        for words in ('Write the plan and its report for my approval, then stop and wait; do not implement.',
                      "Approve the plan but don't implement yet.", 'Stop.'):
            self.assertEqual(self.gate.control_intent(words), 'pause', words)

    def test_approval_that_asks_for_the_build_resumes(self):
        for words in ("Approved: plan r1 as written. Implement it now. Don't commit or push anything.",
                      'Looks good, approve it and check if it worked', 'implement it', 'Yes, approved.',
                      'Continue the approved task.', 'Go ahead.', 'I approve r2'):
            self.assertEqual(self.gate.control_intent(words), 'resume', words)

    def test_an_approval_that_holds_the_build_back_does_not_resume(self):
        # Independent review of rc.32: these lifted a plan-only pause.
        for words in ("Approve the plan but don't build it", 'Approved, but wait for my go',
                      'approved r1. hold off on implementation', 'I approve of stopping here', 'dont build it',
                      'do not ever build it', 'never implement it', 'not yet. implement it later',
                      'Should we implement this now?', 'before you implement it, show me the tests',
                      "Can you explain how you'd build it", 'go ahead and stop', "don't implement it yet"):
            self.assertNotEqual(self.gate.control_intent(words), 'resume', words)
        for words in ("Approve the plan but don't build it", 'dont build it', 'never implement it', "don't implement it yet"):
            self.assertEqual(self.gate.control_intent(words), 'pause', words)

    def test_second_review_cases(self):
        # Second independent review of rc.33: questions, held approvals and feature prose did resume.
        for words in ('Approved?', 'Implement it now?', 'Build it?', "I'm not sure, approve it?",
                      'Approved, but not yet', 'approved. no wait', 'Approved. Hmm, actually stop.',
                      'implement it tomorrow', 'Approve the plan; implement next week', 'build it when I say so',
                      'Implement it once the API is ready', "approve it once I've checked", 'Approved, pending legal review',
                      'Approved except ticket 3', 'Approve it, I mean reject it', 'Build a login page',
                      'Implement dark mode in the settings', 'Approve button should be green', 'build the plan doc',
                      'implement nothing', 'No. Implement it differently', 'go ahead and explain the plan'):
            self.assertNotEqual(self.gate.control_intent(words), 'resume', words)
        for words in ('yes to all, go ahead', 'approved, implement it',
                      'ok build it', "don't push but implement it", "Approved. Don't commit until I review."):
            self.assertEqual(self.gate.control_intent(words), 'resume', words)

    def test_third_review_cases(self):
        for words in ('approved; do not proceed', "approved, don't proceed", "approved, but don't start",
                      "approved, but don't do anything yet", 'approved, but do nothing', 'approved. dont touch the code',
                      'approved, sit tight', 'approved, standby', 'approved; await my signal', 'approved, give me a minute',
                      "approved, i'll tell you when to start", 'approved. let me think about it first',
                      'approved, but first let me review', 'approved, but let me sleep on it', "approved, but let's discuss",
                      'approved, just kidding', 'approved. nvm', 'approved. scratch that', 'approved, do it on monday',
                      'approved, start next sprint', 'approved, morgen', 'approved, nee nog niet',
                      'approved, maar nog niet bouwen', 'approved, wacht even', 'i approve, nog even wachten',
                      'approved, revise first', 'approved, change step 3 first', 'approved, update the plan first',
                      'approved, conditional on review'):
            self.assertNotEqual(self.gate.control_intent(words), 'resume', words)
        for words in ('approved r1', 'approved plan r1', 'Approved — implement it', 'yes, implement it now please',
                      'ok go', 'ja approved', 'yep approved', 'proceed',
                      'Looks good, approve it and check if it worked let me know when also done'):
            self.assertEqual(self.gate.control_intent(words), 'resume', words)

    def test_fourth_review_cases(self):
        for words in ('continue the task tomorrow', 'continue the approved task next week',
                      'continue working. wait for my approval', 'continue the task. hold on',
                      'continue the approved task, actually wait', 'continue now? no wait', 'continue?', 'resume?',
                      'continue working on the plan', 'resume working on revisions only'):
            self.assertNotEqual(self.gate.control_intent(words), 'resume', words)
        for words in ('Approved. Go.', 'Approved, implement r1', 'ok implement', 'yes please implement', 'go for it',
                      'do it', 'yes do it', 'aproved', 'approvd r1', 'goedgekeurd', 'ja, ga je gang',
                      'continue', 'Continue.', 'resume', 'Continue the approved task.', 'please continue'):
            self.assertEqual(self.gate.control_intent(words), 'resume', words)

    def test_an_answer_keeps_its_question_mark(self):
        state = self.gate.fresh_state()
        self.gate.add_words(state, 1, 'approved?', 'answer')
        self.assertNotEqual(state['intents']['1'], 'resume')

    def test_stop_then_go_in_one_message_keeps_the_pause(self):
        state = self.gate.fresh_state()
        self.gate.add_words(state, 5, 'Stop', 'answer')
        self.gate.add_words(state, 5, 'Implement it', 'answer')
        self.assertTrue(state['paused_tasks'])

    def test_fifth_review_cases(self):
        for answers in (['approved r1', 'wait for QA before building'], ['not yet', 'go ahead']):
            state = self.gate.fresh_state()
            self.gate.add_words(state, 1, 'Write the plan, then stop; do not implement.', 'human')
            for answer in answers:
                self.gate.add_words(state, 2, answer, 'answer')
            self.assertTrue(state['paused_tasks'], answers)
        for words in ('approved. implement it now please', 'approved implement it now', 'approved r1 (recommended)'):
            self.assertEqual(self.gate.control_intent(self.gate.re.sub(r'\s*\(recommended\)\s*$', '', words)), 'resume', words)
        self.assertNotEqual(self.gate.control_intent('lgtm, ship it'), 'resume')

    def test_sixth_review_cases(self):
        state = self.gate.fresh_state()
        self.gate.add_words(state, 1, 'Write the plan, then stop; do not implement.', 'human')
        self.gate.add_words(state, 2, 'approve it?', 'answer')
        self.gate.add_words(state, 2, 'go', 'answer')
        self.assertTrue(state['paused_tasks'])
        state = self.gate.fresh_state()
        self.gate.add_words(state, 1, 'Write the plan, then stop; do not implement.', 'human')
        self.gate.add_words(state, 2, 'go', 'human')
        self.assertFalse(state['paused_tasks'])
        self.gate.add_words(state, 3, 'wait, not yet', 'human')
        self.assertTrue(state['paused_tasks'])

    def test_a_stored_question_keeps_its_meaning(self):
        state = self.gate.fresh_state()
        self.gate.add_words(state, 1, 'Approved?', 'human')
        self.assertNotEqual(state['intents']['1'], 'resume')

    def test_feature_prose_is_neither(self):
        for words in ('Add a Stop button to the player.', 'Can you explain how the approval list works?',
                      'The approval list should show older approvals.'):
            self.assertIsNone(self.gate.control_intent(words), words)


# Process smoke (2.16): the classes above decide in this process; these few of their cases run as the host starts the
# hook, so the process wiring (stdin, -I, --hook-protocol, exit code, the process's working folder) stays tested.
PhaseGateHookTestsAsProcess = hook_harness.process_smoke(
    PhaseGateHookTests, ("test_hooqd_session_is_blocked_before_code_and_push",
                         "test_a_drive_letter_path_never_resolves_into_the_process_folder"),
    {f"{__name__}.run_hook": run_hook_process})
ApprovalGateTestsAsProcess = hook_harness.process_smoke(
    ApprovalGateTests, ("test_an_approved_task_allows_code_edits_shell_writes_and_git",
                        "test_shell_writes_into_project_files_are_gated"),
    {f"{__name__}.run_hook": run_hook_process})


if __name__ == "__main__":
    unittest.main()
