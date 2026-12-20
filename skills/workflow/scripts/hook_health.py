"""Check the local package and launcher, without executing hooks or asserting live enforcement."""
import json
from pathlib import Path
import shutil
import subprocess

EVENTS = {
    'SessionStart': 'duplicate_skills.py',
    'PreToolUse': 'approval.py',
    'PostToolUse': 'phase_gate.py',
    'UserPromptSubmit': 'phase_gate.py',
}


MATCHERS = {
    'PreToolUse': 'Edit|Write|MultiEdit|NotebookEdit|Bash|PowerShell|Skill|mcp__.*([Cc]reate|[Ww]rite|[Ee]dit|[Dd]elete|[Aa]pply|[Uu]pdate|[Ii]mport|[Ee]xecute|[Mm]anage).*',
    'PostToolUse': 'Bash|PowerShell|Read|Edit|Write|MultiEdit|AskUserQuestion',
}


def problems(root):
    hooks = root / 'hooks'
    try:
        events = json.loads((hooks / 'hooks.json').read_text(encoding='utf-8'))['hooks']
        for event, script in EVENTS.items():
            command = 'python -X utf8 -I "${CLAUDE_PLUGIN_ROOT}/hooks/' + script + '"'
            if script == 'phase_gate.py':
                command += ' --hook-protocol=1'
            if not (hooks / script).is_file() or not any(
                item.get('type') == 'command' and item.get('command') == command
                for group in events[event]
                if (group.get('matcher') == MATCHERS[event] if event in MATCHERS else 'matcher' not in group)
                for item in group['hooks']
            ):
                yield f'Check {event} registration and {script}.'
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        yield f'Cannot verify hook declarations: {exc}'
    launcher = shutil.which('python')
    if not launcher or Path(launcher).parent.name.lower() == 'windowsapps':
        yield 'The hook command needs python. It is missing or resolves to a Windows app alias. Verify the host runtime.'
        return
    try:
        result = subprocess.run(
            [launcher, '-X', 'utf8', '-I', '-S', '-c', 'import sys; print(*sys.version_info[:2])'],
            check=True, timeout=5, capture_output=True)
        version = result.stdout.split()
        if len(version) != 2 or version[0] != b'3' or not version[1].isdigit() or int(version[1]) < 10:
            yield 'Cannot confirm Python 3.10 or later in the Python 3 series for the hook launcher.'
    except (OSError, subprocess.SubprocessError):
        yield 'The configured python command failed its isolated runtime probe.'


def main():
    issues = list(problems(Path(__file__).resolve().parents[3]))
    for issue in issues:
        print('WARNING:', issue)
    if not issues:
        print('Local hook declarations, files and python launcher found.')
    print('Live registration and enforcement unverified. Check the current host separately.')
    return int(bool(issues))


if __name__ == '__main__':
    raise SystemExit(main())
