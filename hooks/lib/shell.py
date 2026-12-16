"""Shell commands: the one tokenizer (`lex`, `parse`), the one command table and what a command writes.

Moved from phase_gate.py and approval.py (audit 2026-12, A1/A2). `lex` turns a command into words and operators,
`parse` into typed `Segment`s (program, args, redirects, inputs, piped); `shell_writes` places each write as a
`Target`. The command table below (read-only programs, read-only git subcommands, wrappers, writers by argument
position, runners) is the only list of programs: the fast path of approval.py, `classify`, `shell_writes` and
`cannot_place` all read it.
"""
from __future__ import annotations

import os
import posixpath
import re
import tempfile
from pathlib import Path
from typing import Any, Callable, Iterator

from .types import Segment
from .paths import PACKAGE, absolute, is_absolute, slash, worktree
from .commands import (CD_COMMANDS, CONTENT_WRITERS, COPIERS, EVERY_ARGUMENT, FIRST_ARGUMENT,  # noqa: F401
                       FIRST_IS_NOT_A_FILE, GIT_READS, GIT_WRITES, INTERPRETERS, KEYWORDS, LAST_ARGUMENT, MOVERS,
                       PIPELINE_WRITERS, POSIX_WRITERS, READ_PROGRAMS, REMOVERS, RENAMERS, RUNNERS, SUBCOMMAND_WRITES,
                       SUBSHELLS, VALUE_OPTIONS, WRAPPER_OPERANDS, WRAPPER_VALUES, WRITE_PROGRAMS, WRITES_UNLESS,
                       WRITES_WITH)


EDIT_TOOLS = ('Edit', 'Write', 'MultiEdit', 'NotebookEdit')

SHELLS = ('Bash', 'PowerShell')

MCP_WRITE = re.compile(r'create|write|edit|delete|apply|update|import|execute|manage', re.I)

MCP_PATH_KEYS = ('file_path', 'filePath', 'path', 'notebook_path', 'target_path', 'targetPath', 'filename', 'file',
                 'destination', 'uri')

NULL_TARGETS = ('/dev/null', '/dev/stdout', '/dev/stderr', 'nul', '$null')

# Shell writes. Interpreter code that writes files: Python, Node, PHP, Ruby, .NET (E4: node -e writeFileSync).
CODE_WRITE = re.compile(r"\bopen\([^)]*,\s*['\"](?:[wax]|r\+)b?\+?['\"]|\.write_(?:text|bytes)\(|\b(?:write|append)File(?:Sync)?\b"
                        r"|\bcreateWriteStream\b|\b(?:unlink|rm|rename|copyFile)Sync\b|\bos\.(?:remove|unlink|rename|replace)\("
                        r"|\bshutil\.(?:copy\w*|move|rmtree)\(|\.unlink\(|\bfile_put_contents\(|\bFile\.write\("
                        r"|\b(?:WriteAll|AppendAll)\w*\(|\bos\.(?:rmdir|removedirs|makedirs|mkdir|symlink|truncate)\("
                        r"|\bos\.system\(|\bsubprocess\.|\bchild_process\b|\b(?:exec|spawn)Sync\(|\.(?:rmdir|touch|symlink_to)\(")

DOTNET_WRITE = re.compile(r"\b(?:WriteAll|AppendAll)\w*\(\s*(['\"])(.+?)\1")

RECORD_TOOL = PACKAGE.joinpath('skills', 'workflow', 'scripts', 'record.py').as_posix()

HEREDOC = re.compile(r'<<-?\s*([\'"]?)([A-Za-z_]\w*)\1')

HERE_STRING = re.compile(r'@([\'"])\r?\n(.*?)\r?\n\1@', re.S)


# H4: label words that mark a write as a deletion (or emptying) or as a move, for the small-change route.
DELETING, MOVING = ' deleting ', ' moving or renaming '

PS_TARGET = ('path', 'literalpath', 'filepath', 'destination', 'dest', 'pspath', 'lp')

PS_VALUE = PS_TARGET + ('value', 'encoding', 'itemtype', 'type', 'filter', 'include', 'exclude', 'name', 'newname',
                        'erroraction', 'stream', 'width', 'inputobject', 'credential', 'delimiter', 'warningaction',
                        'argumentlist', 'args', 'workingdirectory', 'redirectstandardoutput', 'redirectstandarderror',
                        'redirectstandardinput', 'verb', 'windowstyle', 'destinationpath', 'outfile')


def git_clean_called(command: str, powershell: bool) -> bool:
    """A `git clean` that deletes (not `-n`/`--dry-run`), read from the parsed command words, so the words "git clean"
    inside a commit message, an echo or a heredoc body never count."""
    text, _ = split_bodies(command)
    for words, _ in segments(lex(text, powershell)):
        words = unwrap(words, None, powershell)
        name = program_name(words[0], powershell) if words else ''
        if name in SUBSHELLS:
            # A subshell's command text (`bash -lc "..."`, `powershell -Command "..."`, `cmd /c ...`) is read as well.
            given = subshell_text(name, words[1:])
            if given is not None and given[2] != 'unreadable' and git_clean_called(given[0], given[1]):
                return True  # only the first flag is read: the rest is its command text (review V10)
            continue
        if name != 'git':
            continue
        args, i = words[1:], 0
        while i < len(args) and args[i].startswith('-'):
            i += 2 if args[i] in ('-C', '-c', '--git-dir', '--work-tree', '--namespace') else 1
        if i < len(args) and args[i] == 'clean':
            rest = args[i + 1:]
            if not any(a in ('-n', '--dry-run') or re.fullmatch(r'-[A-Za-z]*n[A-Za-z]*', a) for a in rest):
                return True
    return False


def lex(text: str, powershell: bool) -> list[tuple[str, str]]:
    """Words and operators. Quotes are removed without escape handling, so Windows paths keep their backslashes."""
    out: list[tuple[str, str]] = []
    word, started, quote, depth, i = '', False, '', 0, 0

    def flush() -> None:
        nonlocal word, started
        if started:
            out.append(('w', word))
        word, started = '', False

    while i < len(text):
        c = text[i]
        if quote:
            if quote == '"' and not powershell and c == '\\' and text[i + 1:i + 2] in ('"', '\\'):
                word += text[i + 1]  # bash: \" and \\ inside double quotes (Putten: `"... (user: \"let's ...\")"`)
                i += 2
                continue
            if c == quote:
                quote = ''
            else:
                word += c
            i += 1
            continue
        if c == '\\' and not powershell and text[i + 1:i + 2] in (' ', '\t'):
            word += text[i + 1]  # sh: `\ ` is a space inside the word (`touch src/sp\ ace.txt` writes one file)
            started = True
            i += 2
            continue
        if c in '"\'':
            quote, started = c, True
        elif c == '#' and not started:
            while i < len(text) and text[i] != '\n':
                i += 1
            continue
        elif c in ' \t\r':
            flush()
        elif c in '\n;':
            flush()
            out.append(('op', ';'))
        elif text.startswith(('&&', '||'), i):
            flush()
            out.append(('op', ';'))
            i += 1
        elif c == '|':
            flush()
            out.append(('op', '|'))
        elif c == '(' and started:
            depth += 1
            word += c
        elif c == ')' and depth:
            depth -= 1
            word += c
        elif text.startswith('{}', i):  # find -exec ... {} and xargs -I {}: a placeholder word, not a group
            word += '{}'
            started = True
            i += 1
        elif c in '(){}' and not (c == '{' and started) and not (c == '}' and started):
            flush()
            out.append(('op', ';'))
        elif c == '>' or (c == '&' and text.startswith('&>', i)):
            fd = '&' if c == '&' else ('1' if not started else word if word in ('1', '2', '3', '*') else None)
            if c == '&':
                i += 1
            if fd is None:
                flush()
                fd = '1'
            else:
                word, started = '', False
            i += 1
            while i < len(text) and text[i] in '>|':
                i += 1
            if i < len(text) and text[i] == '&':  # 2>&1, >&2: a copy of a stream, no file
                i += 1
                while i < len(text) and (text[i].isdigit() or text[i] == '-'):
                    i += 1
                continue
            out.append(('op', 'redir:' + fd))
            continue
        elif c == '<':
            flush()
            while i < len(text) and text[i] in '<-':
                i += 1
            out.append(('op', 'in'))
            continue
        elif c == '&':
            flush()
            if not powershell:
                out.append(('op', ';'))
        else:
            word += c
            started = True
        i += 1
    flush()
    return out


def segments(tokens: list[tuple[str, str]]) -> Iterator[tuple[list[str], list[str]]]:
    """(words, redirect targets) per simple command. Every output stream counts (T1: `2> f` and `exec 3>f` write
    too); a copy of a stream (`2>&1`) names no file and /dev/null or $null is left out where the target is added."""
    for words, redirects, _ in segments_with_inputs(tokens):
        yield words, redirects


def segments_with_inputs(tokens: list[tuple[str, str]]) -> Iterator[tuple[list[str], list[str], list[str]]]:
    """(words, redirect targets, input files of `<`) per simple command."""
    for words, redirects, inputs, _ in piped_segments(tokens):
        yield words, redirects, inputs


def piped_segments(tokens: list[tuple[str, str]]) -> Iterator[Segment]:
    """(words, redirect targets, input files of `<`, whether a pipe feeds it) per simple command."""
    words: list[str] = []
    redirects: list[str] = []
    inputs: list[str] = []
    pending = ''
    piped = False
    for kind, value in tokens:
        if kind == 'op' and value in (';', '|'):
            yield Segment(words, redirects, inputs, piped)
            words, redirects, inputs, pending, piped = [], [], [], '', value == '|'
        elif kind == 'op':
            pending = value
        elif pending:
            (redirects if pending.startswith('redir:') else inputs).append(value)
            pending = ''
        else:
            words.append(value)
    yield Segment(words, redirects, inputs, piped)


def parse(text: str, powershell: bool) -> list[Segment]:
    """The simple commands of a command line (heredoc bodies already split off), each a typed Segment."""
    return list(piped_segments(lex(text, powershell)))


def split_bodies(command: str) -> tuple[str, list[str]]:
    """The command without heredoc and PowerShell here-string bodies, and those bodies."""
    bodies = [m.group(2) for m in HERE_STRING.finditer(command)]
    command = HERE_STRING.sub("''", command)
    lines, kept, i = command.split('\n'), [], 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        i += 1
        for found in HEREDOC.finditer(line):
            body = []
            while i < len(lines) and lines[i].strip() != found.group(2):
                body.append(lines[i])
                i += 1
            i += 1
            bodies.append('\n'.join(body))
    return '\n'.join(kept), bodies


def path_literals(code: str) -> list[str]:
    """Quoted strings in inline code that look like file paths."""
    found = []
    for match in re.finditer(r'([\'"])((?:(?!\1)[^\n])+?)\1', code):
        text = match.group(2).strip()
        if '://' in text or not re.fullmatch(r'[\w.~:$/\\ -]+', text):
            continue
        if (('/' in text or '\\' in text) and re.search(r'[A-Za-z0-9]{2}', text)) or re.search(r'\w\.\w{1,6}$', text):
            found.append(text)
    return found


def ps_params(args: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    named: dict[str, list[str]] = {}
    positional: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        if re.match(r'^-[A-Za-z]', arg):
            name, _, inline = arg[1:].partition(':')
            name = name.lower()
            if inline:
                named.setdefault(name, []).append(inline)
            elif name in PS_VALUE and i + 1 < len(args):
                named.setdefault(name, []).append(args[i + 1])
                i += 1
        else:
            positional.append(arg)
        i += 1
    return named, positional


def git_writes(args: list[str], here: str) -> list[tuple[str, str, str]]:
    repo, alias, i = here, False, 0
    while i < len(args):
        arg = args[i]
        if arg in ('-C', '-c') and i + 1 < len(args):
            if arg == '-C':
                repo = absolute(args[i + 1], repo)
            else:
                alias = alias or args[i + 1].lower().startswith('alias.')
            i += 2
            continue
        if arg.startswith('--work-tree='):
            repo = absolute(arg.split('=', 1)[1], repo)
        elif not arg.startswith('-'):
            break
        i += 1
    sub, rest = (args[i], args[i + 1:]) if i < len(args) else ('', [])
    write = (sub in GIT_WRITES or (sub == 'reset' and '--hard' in rest)
             or (sub == 'clean' and not {'-n', '--dry-run'} & set(rest))
             or (sub == 'checkout' and bool({'--', '.', '-f', '--force'} & set(rest)))
             or (sub == 'stash' and rest[:1] in ([], ['pop'], ['apply'], ['push'], ['save'], ['drop'], ['clear']))
             or (sub == 'branch' and bool({'-D', '--force'} & set(rest)))
             or (sub == 'worktree' and rest[:1] == ['add']) or (alias and bool(sub)))
    if not write:
        return []
    shown = {'reset': ' --hard', 'branch': ' -D', 'worktree': ' add'}.get(sub, '')
    if sub == 'commit' and any(a == '--amend' for a in rest):
        shown = ' --amend'  # rewrites an earlier commit: never a lightweight commit
    files = git_file_writes(sub, rest, repo)
    return [('git', repo, f"`git {sub}{shown}`" + (GIT_FILE_WRITE if files else ''))] + files


GIT_FILE_WRITE = ' of files'  # marks the git target of a command whose written files are separate path targets (H3)

GIT_APPLY_VALUES = ('--whitespace', '--exclude', '--include', '--directory', '--build-fake-ancestor')

GIT_RESTORE_VALUES = ('-s', '--source', '--conflict')


def git_file_writes(sub: str, rest: list[str], repo: str) -> list[tuple[str, str, str]]:
    """H3 (D36): the files `git apply`, `git checkout ... -- <files>` and `git restore <files>` write, as path targets
    judged like an Edit (approval and write_paths). A patch the gate cannot read becomes a 'refused' target."""
    top = worktree(repo) or repo
    if sub == 'checkout' and '--' in rest:
        return [('path', absolute(f, repo), f'`git checkout` of {f}') for f in rest[rest.index('--') + 1:]]
    if sub == 'restore':
        files, skip, literal = [], False, False
        for arg in rest:
            if skip:
                skip = False
            elif literal or not arg.startswith('-'):
                files.append(arg)
            elif arg == '--':
                literal = True
            elif arg in GIT_RESTORE_VALUES:
                skip = True
        return [('path', absolute(f, repo), f'`git restore` of {f}') for f in files]
    if sub != 'apply' or (set(rest) & {'--check', '--stat', '--numstat', '--summary'} and '--apply' not in rest):
        return []  # a report on the patch stays an approval-only git write, as before H3 (owner: preserve protections)
    patches, strip, prefix, value_of = [], 1, '', None
    for arg in rest:
        if value_of == '-p' and arg.isdigit():
            strip = int(arg)
        elif value_of == '--directory':
            prefix = arg.strip('/') + '/'
        elif value_of:
            pass  # the value of another option, such as --whitespace nowarn
        elif arg in GIT_APPLY_VALUES or arg == '-p':
            value_of = arg  # the value is the next word
            continue
        elif re.fullmatch(r'-p\d+', arg):
            strip = int(arg[2:])
        elif arg.startswith('--directory='):
            prefix = arg.split('=', 1)[1].strip('/') + '/'
        elif arg == '-' or not arg.startswith('-'):
            patches.append(arg)
        value_of = None
    reason = ("workflow-axa: `git apply` was refused because the gate cannot read the patch {what}, so it cannot check "
              "which files it changes against the approved plan. Save the patch as a file and pass its path to "
              "`git apply`, or make the change with the Edit tool.")
    if not patches or '-' in patches:
        return [('refused', repo, reason.format(what='from standard input'))]
    targets = []
    for name in patches:
        try:
            text = Path(absolute(name, repo)).read_text(encoding='utf-8', errors='replace')
        except (OSError, ValueError) as error:
            return [('refused', repo, reason.format(what=f'{name} ({type(error).__name__})'))]
        files = patch_files(text, strip)
        if not files:
            return [('refused', repo, reason.format(what=f'{name} (it names no files)'))]
        targets += [('path', absolute(prefix + f, top), f'`git apply` writing {prefix + f}') for f in files]
    return list(dict.fromkeys(targets))  # each file once per command, also across patches


def patch_files(text: str, strip: int = 1) -> list[str]:
    """The files a unified or git diff touches, from its headers: `diff --git a/x b/y`, `--- a/x`, `+++ b/y`, and
    rename/copy lines. /dev/null (a new or deleted file's other side) is skipped; `strip` is git apply's -p.
    Header lines count only outside hunks: each `@@ -a,b +c,d @@` is followed by its b old and d new lines, so a
    removed line starting with "-- " or an added line starting with "++ " inside a hunk is never read as a header."""
    def cut(name: str) -> str:
        name = name.strip().strip('"')
        parts = name.split('/')
        return '/'.join(parts[strip:]) if len(parts) > strip else ''

    files: list[str] = []
    old = new = 0  # lines left in the current hunk
    for line in text.splitlines():
        if (old > 0 or new > 0) and line[:1] not in ('', ' ', '+', '-', '\\'):
            old = new = 0  # not hunk content (a hunk shorter than it said): read the line as a header again
        if old > 0 or new > 0:
            if line.startswith('\\'):
                continue  # "\ No newline at end of file"
            if line.startswith('-'):
                old -= 1
            elif line.startswith('+'):
                new -= 1
            else:
                old, new = old - 1, new - 1  # context (also a blank context line)
            continue
        names: list[str] = []
        found = re.match(r'^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@', line)
        if found:
            old, new = int(found.group(1) or 1), int(found.group(2) or 1)
            continue
        found = re.match(r'^diff --git (\S+) (\S+)\s*$', line)
        if found:
            names += [cut(found.group(1)), cut(found.group(2))]
        found = re.match(r'^(?:---|\+\+\+) ([^\t]+)', line)
        if found and found.group(1).strip() != '/dev/null':
            names.append(cut(found.group(1)))
        found = re.match(r'^(?:rename|copy) (?:from|to) (.+?)\s*$', line)
        if found:
            names.append(found.group(1).strip('"'))
        files += [n for n in dict.fromkeys(names) if n and n not in files]
    return files


OFFER_WRITES = ('create', 'revise', 'derive', 'presentation', 'approve', 'revoke')

OFFER_LABEL = '`record.py offer '

DERIVE_LABEL = re.compile(r'\A`record\.py offer derive` writing (.*) from offer #(\S*)\Z')


def derive_label(folder: str, parent: str) -> str:
    return f'`record.py offer derive` writing {folder} from offer #{parent}'


def derive_call(label: str) -> tuple[str, str] | None:
    """The folder and parent offer of a `record.py offer derive` target, as shell_writes labelled it."""
    found = DERIVE_LABEL.match(label)
    return (found.group(1), found.group(2)) if found else None


# Placement of shell writes (T1/R1 of the 2026-12 hook audit). In an active session a write the checker can't place is
# refused: it becomes an ('unplaced', place, reason) target, where place is the file or folder it reaches ('' when it
# can't be known). approval.py refuses it unless the place is outside the project, or an approved offer lists the exact
# command as `run: <command>`.
RUN_TIME_WORD = '$__workflow_axa_run_time__'

MKTEMP_WORD = slash(os.path.join(tempfile.gettempdir(), 'workflow-axa-mktemp'))

TEMP_NAMES = ('TMPDIR', 'TMP', 'TEMP', 'RUNNER_TEMP')


PS_READ = re.compile(r'^(?:get|select|where|foreach|measure|test|resolve|compare|format|convertto|convertfrom|join|split'
                     r'|sort|group|write|read|wait|find|search|show|trace|start-sleep|clear-host'
                     r'|out-(?:string|host|null|default|gridview)$)(?:-|$)')


INLINE_FLAGS = re.compile(r'^(?:-c|-e|-E|-r|--eval|-command|/c|/k|-encodedcommand|-enc|-ec)$|^-[a-zA-Z]*c[a-zA-Z]*$', re.I)

PS_COMMAND = re.compile(r'^[-/](?:c|co|com|comm|comma|comman|command)$', re.I)

PS_ENCODED = re.compile(r'^[-/](?:e|ec|en|enc|enco|encod|encode|encoded|encodedc\w*)$', re.I)

PS_FILE = re.compile(r'^[-/](?:f|fi|fil|file)$', re.I)

PS_VALUED = {'-executionpolicy', '-ep', '-ex', '-exe', '-exec', '-windowstyle', '-w', '-win', '-version', '-v',
             '-inputformat', '-if', '-inp', '-outputformat', '-of', '-o', '-out', '-configurationname', '-config',
             '-workingdirectory', '-wd', '-settingsfile', '-psconsolefile', '-custompipename', '-encodedarguments',
             '-ea'}

DOTNET_READ = re.compile(r'::(?:Exists|ReadAll\w*|ReadLines|Get\w*|Combine|Join\w*|OpenRead|OpenText|Parse|Equals|'
                         r'Format|Now|UtcNow|IsNullOrEmpty|IsNullOrWhiteSpace|IsPathRooted|HasExtension)\b', re.I)

NEST_LIMIT = 6


def program_name(word: str, powershell: bool = False) -> str:
    """A command word as the program it runs: its file name without .exe/.cmd/.bat, lower case. In sh a backslash only
    escapes the next character, so `r\\m` and `\\rm` run rm (T1); a Windows path keeps its separators. In PowerShell
    the backtick is the escape character."""
    w = word.replace('`', '') if powershell else word
    if not powershell and '\\' in w and '/' not in w and not re.match(r'^(?:[A-Za-z]:|\.{1,2}\\|\\\\)', w):
        w = w.replace('\\', '')
    return re.sub(r'\.(?:exe|cmd|bat|com)$', '', slash(w).rsplit('/', 1)[-1].lower())


def shell_words(text: str) -> list[str]:
    return [value for kind, value in lex(text, False) if kind == 'w']


def unwrap(words: list[str], assign: Callable[[str, str], None] | None = None, powershell: bool = False) -> list[str]:
    """The words of the command a segment really runs: shell keywords, variable assignments (handed to `assign`) and
    wrappers that run another command (sudo, env -i, timeout 5, nice -n 10, busybox, npx, ...) with their options are
    skipped."""
    words = list(words)
    while words:
        first = words[0]
        found = re.match(r'^([A-Za-z_]\w*)=(.*)$', first, re.S)
        if found:
            if assign:
                assign(found.group(1), found.group(2))
            words = words[1:]
            continue
        if first in KEYWORDS:
            words = words[1:]
            continue
        name = program_name(first, powershell)
        if name not in WRAPPER_VALUES:
            break
        words = words[1:]
        values = WRAPPER_VALUES[name]
        while words and words[0].startswith('-') and words[0] != '-':
            option = words.pop(0)
            if option == '--':
                break
            if name == 'env' and option in ('-S', '--split-string') and words:
                words = shell_words(words.pop(0)) + words
            elif option in values and words:
                words.pop(0)
        for _ in range(WRAPPER_OPERANDS.get(name, 0)):
            if words:
                words.pop(0)
    return words


def classify(name: str, args: list[str], powershell: bool = False) -> str:
    """'read' for a program that only reads (or a writer whose write option is absent), 'runner' for one that runs
    project code or tools (its operands are inputs: a residual limit, docs/RULE-CONTRACTS.md), else 'write'."""
    options = [a for a in args if a.startswith('-')]
    first = next((a.lower() for a in args if not a.startswith('-')), '')
    pattern = SUBCOMMAND_WRITES.get((name, first))
    if pattern is not None:
        return 'read' if any(re.match(pattern, o) for o in options) else 'write'
    if name in WRITES_WITH:
        given = args if name == 'find' else options + args[:1] if name in ('tar', 'bsdtar') else options
        return 'write' if any(re.match(WRITES_WITH[name], a) for a in given) else 'read'
    if name in WRITES_UNLESS:
        return 'read' if any(re.match(WRITES_UNLESS[name], o) for o in options) else 'write'
    if name in ('perl', 'ruby') and any(re.match(r'^-[A-Za-z]*i', a) for a in options):
        return 'write'
    if name in SUBSHELLS + INTERPRETERS:
        return 'write' if any(INLINE_FLAGS.match(a) for a in args) else 'runner'
    if name in READ_PROGRAMS or PS_READ.match(name):
        return 'read'
    if name in RUNNERS:
        return 'runner'
    return 'write'


def subshell_text(name: str, args: list[str]) -> tuple[str, bool, str] | None:
    """The command text a shell is given to run: (text, powershell, how) with how 'plain', 'encoded' or 'unreadable';
    None when it runs a script file or nothing. Covers combined flags (`bash -lc`), `cmd /c` with its words unquoted,
    PowerShell's -Command (and its prefixes), a first positional command (Windows PowerShell) and -EncodedCommand."""
    if name == 'cmd':
        for i, arg in enumerate(args):
            if re.match(r'^/[ckr]', arg, re.I):
                return ' '.join(([arg[2:]] if arg[2:] else []) + args[i + 1:]), False, 'plain'
        return None
    if name in ('powershell', 'pwsh'):
        i = 0
        while i < len(args):
            arg = args[i]
            if PS_ENCODED.match(arg):
                try:
                    import base64
                    return base64.b64decode(args[i + 1], validate=True).decode('utf-16-le'), True, 'encoded'
                except (IndexError, ValueError, UnicodeDecodeError):
                    return '', True, 'unreadable'
            if PS_COMMAND.match(arg):
                rest = args[i + 1:]
                return (' '.join(rest), True, 'plain') if rest != ['-'] else ('', True, 'unreadable')
            if PS_FILE.match(arg):
                return None
            if arg.lower() in PS_VALUED:
                i += 2
                continue
            if arg.startswith(('-', '/')):
                i += 1
                continue
            return (' '.join(args[i:]), True, 'plain') if name == 'powershell' else None
        return None
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ('-o', '+o', '-O', '+O', '--rcfile', '--init-file'):
            i += 2
            continue
        if arg == '--' or not arg.startswith(('-', '+')):
            return None
        if re.fullmatch(r'-[a-zA-Z]*c[a-zA-Z]*', arg):
            rest = args[i + 1:]
            while rest and rest[0].startswith(('-', '+')) and rest[0] not in ('-', '--'):
                rest = rest[2:] if rest[0] in ('-o', '+o', '-O', '+O') else rest[1:]
            return (rest[0] if rest else ''), False, 'plain'
        i += 1
    return None


def substitutions(text: str, powershell: bool, cwd: str | None) -> tuple[str, list[str]]:
    """The command with each command substitution ($(...), `...` in sh, <(...) and >(...)) replaced by one run-time
    word, and the commands inside them (T1: `echo $(rm f)`). Single quotes keep their text; a substitution of a bare
    `mktemp` becomes a place in the temp folder and `pwd` the working folder, so `rm -rf "$tmp"` stays placeable."""
    out: list[str] = []
    found: list[str] = []
    i, n, quote = 0, len(text), ''
    escape = '`' if powershell else '\\'

    def hole(body: str) -> str:
        words = body.split()
        if words[:1] == ['mktemp'] and not any(w.startswith(('-p', '--tmpdir')) or '/' in w for w in words[1:]):
            return MKTEMP_WORD
        if [w.lower() for w in words] in (['pwd'], ['get-location'], ['$pwd']) and cwd:
            return cwd
        return RUN_TIME_WORD

    while i < n:
        c = text[i]
        if quote == "'":
            quote = '' if c == "'" else quote
            out.append(c)
            i += 1
            continue
        if c == escape and i + 1 < n:
            out.append(text[i:i + 2])
            i += 2
            continue
        opener = text[i:i + 2]
        if opener == '$(' or (opener in ('<(', '>(') and not quote and not powershell):
            depth, j, inner_quote = 1, i + 2, ''
            while j < n and depth:
                ch = text[j]
                if inner_quote:
                    if ch == inner_quote:
                        inner_quote = ''
                    elif ch == escape and inner_quote == '"':
                        j += 1
                elif ch in '\'"':
                    inner_quote = ch
                elif ch == escape:
                    j += 1
                elif ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
                j += 1
            body = text[i + 2:j - 1] if depth == 0 else text[i + 2:]
            found.append(body)
            out.append(hole(body))
            i = j
            continue
        if c == '`' and not powershell:
            j = text.find('`', i + 1)
            body = text[i + 1:j] if j >= 0 else text[i + 1:]
            found.append(body)
            out.append(hole(body))
            i = j + 1 if j >= 0 else n
            continue
        if c == "'" and not quote:
            quote = "'"
        elif c == '"':
            quote = '' if quote == '"' else '"'
        out.append(c)
        i += 1
    return ''.join(out), found


def glob_one(pattern: str) -> list[str]:
    import glob
    return glob.glob(pattern)[:1]


def shell_writes(command: str, cwd: str | None, powershell: bool = False,
                 depth: int = 0) -> list[tuple[str, str, str]]:
    """What a shell command writes, best effort: ('path', absolute path, label), ('git', repository folder, label),
    ('ambiguous', relative path, label) for a write relative to a folder an unresolved variable named (cwd None), and
    ('unplaced', place, reason) for a write the checker can't place (T1): a program it doesn't know as read-only that
    names an existing file or folder, a writer whose target is known only at run time, and a writer run through
    command substitution, eval, Invoke-Expression, xargs, find -exec, Start-Process or an encoded command."""
    if depth > NEST_LIMIT:
        return [('unplaced', '', 'a command nested more deeply than the checker reads')]
    text, bodies = split_bodies(command)
    here = None if cwd is None else absolute(cwd, '') if cwd else ''
    text, inner_commands = substitutions(text, powershell, here)
    writes: list[tuple[str, str, str]] = []
    names: dict[str, str] = {}  # shell variables set earlier in the command (f=docs/plans/t/PLAN.md, $f = '...')
    places = {'HOME': slash(str(Path.home())), 'USERPROFILE': slash(str(Path.home())),
              **{name: slash(tempfile.gettempdir()) for name in TEMP_NAMES}}

    def expand(value: str) -> str:
        value = re.sub(r'\$\{?env:(\w+)\}?|%(\w+)%', lambda m: places.get((m.group(1) or m.group(2)).upper(),
                                                                          m.group(0)), value, flags=re.I)

        def one(m: re.Match[str]) -> str:
            name = m.group(1)
            if name in names:
                return names[name]
            if name.upper() == 'PWD' and here:
                return here
            if name.upper() in places and (name.isupper() or powershell):
                return places[name.upper()]
            return m.group(0)
        return re.sub(r'\$\{?(\w+)\}?', one, value)

    def assign(name: str, value: str) -> None:
        names[name] = expand(value)

    def add(target: str, label: str) -> None:
        target = expand(target)
        if not target or target.lower() in NULL_TARGETS or target.startswith('-'):
            return
        if '$' in target or (not powershell and '`' in target):
            writes.append(('unplaced', '', f'{label}, a place known only while the command runs'))
            return
        if here is None and not re.match(r'^(?:[A-Za-z]:|[\\/]|~)', target):
            writes.append(('ambiguous', target, label))  # relative to a folder an unresolved variable named
            return
        writes.append(('path', absolute(target, here or ''), label))

    def unplaced(target: str, reason: str) -> None:
        target = expand(target)
        if '$' in target or (not here and not is_absolute(target)):
            writes.append(('unplaced', '', reason))
        else:
            writes.append(('unplaced', absolute(target, here or ''), reason))

    def indirect(inner: str, how: str, ps: bool = powershell) -> None:
        """A command run by another (substitution, eval, Start-Process, encoded): refused wherever it writes."""
        for kind, where, label in shell_writes(inner, here, ps, depth + 1):
            reason = label if kind == 'unplaced' and label.startswith(how) else f'{how} runs a write ({label})'
            writes.append(('unplaced', where if kind in ('path', 'unplaced') else '', reason))

    def named_places(program: str, args: list[str]) -> None:
        """A program the checker doesn't know as read-only: every existing file or folder it names is a place it may
        write (deny by default, T1)."""
        for arg in args:
            value = expand(arg)
            value = re.sub(r'^-{1,2}[\w-]+[=:]', '', value)
            value = re.sub(r'^[A-Za-z]\w*=', '', value)
            if not value or value.startswith('-') or '$' in value or '\n' in value or len(value) > 1024:
                continue
            if not is_absolute(value) and not value.startswith('~') and not here:
                continue
            place = absolute(value, here or '')
            try:
                exists = os.path.lexists(place) or (bool(re.search(r'[*?\[]', place)) and bool(glob_one(place)))
            except (OSError, ValueError):
                continue
            if exists:
                writes.append(('unplaced', place, f'`{program}` names {value}, and the checker does not know what '
                                                  'that program writes'))

    for inner in inner_commands:
        indirect(inner, f'the command substitution `{inner.strip()[:60]}`')
    for found in DOTNET_WRITE.finditer(text):
        add(found.group(2), f'a .NET file write into {found.group(2)}')
    for words, redirects, inputs, piped in piped_segments(lex(text, powershell)):
        # H4: a redirect from nothing (`> f`, `: > f`, `cat /dev/null > f`) empties the file. `>>` cannot be told apart
        # here, so it is counted as emptying too; that only matters on the small-change route, where it is refused.
        empties = [w.lower() for w in words] in ([], [':'], ['true'], ['cat', '/dev/null'], ['type', 'nul'])
        for target in redirects:
            add(target, f'a redirect{DELETING if empties else " into "}{target}')
        if len(words) >= 3 and re.fullmatch(r'\$[A-Za-z_]\w*', words[0]) and words[1] == '=':
            names[words[0][1:]] = expand(words[2])  # PowerShell: $f = 'path'
            continue
        words = unwrap(words, assign, powershell)
        if not words:
            continue
        called = re.fullmatch(r'\$(?:\{(\w+)\}|(\w+))', words[0])
        held = names.get((called.group(1) or called.group(2)) if called else '', '')
        if 'record.py' in held:
            # 2026-11-11 (E36, D36): `R="python ... record.py" && $R append docs/plans/<task>/...` hid the record write,
            # so the current task never followed it. Only a variable set earlier in this command and holding record.py.
            words = [w.strip('"\'') for w in held.split()] + words[1:]
        elif held and '$' not in held:
            words = unwrap(shell_words(held) + words[1:], assign, powershell) or words
        name = program_name(words[0], powershell)
        args = words[1:]
        plain = [a for a in args if not a.startswith('-')]
        if '$' in words[0] or (not powershell and '`' in words[0]) or (words[0].startswith('[') and '::' in words[0]):
            if words[0].startswith('[') and DOTNET_READ.search(words[0]):
                continue
            literals = [expand(t) for t in path_literals(words[0]) + re.findall(r'[(,]\s*([^,()\s]+)', words[0])]
            named_places(words[0][:40], args + literals)  # a program known only at run time, or a .NET call
            continue
        if powershell and piped and name in PIPELINE_WRITERS and not pipeline_target(name, args):
            # A writer cmdlet fed by a pipeline with no path of its own writes, moves or deletes what the pipeline
            # names (`Get-ChildItem src | Remove-Item`), known only while it runs: the twin of `ls src | xargs rm`.
            writes.append(('unplaced', '', f'`{words[0]}` acting on the names a pipeline gives it while running'))
            continue
        if name in CD_COMMANDS:
            if plain and plain[-1] != '-':
                target = expand(plain[-1])  # rc3 trial L6: `cd "$R"` was not expanded, so records looked like code
                if '$' in target or (here is None and not re.match(r'^(?:[A-Za-z]:|[\/]|~)', target)):
                    here = None  # unresolved: later relative writes need an explicit path
                else:
                    here = absolute(target, here or '')
        elif name == 'git':
            git_targets = git_writes(args, here or '')
            writes += [('ambiguous', '', label) if here is None and not re.match(r'^(?:[A-Za-z]:|/)', repo) else
                       (kind, repo, label) for kind, repo, label in git_targets]
        elif name in SUBSHELLS:
            given = subshell_text(name, args)
            if given is None:
                continue  # a script file or an interactive shell: a runner
            inner, ps, how = given
            if how == 'unreadable':
                writes.append(('unplaced', '', f'`{words[0]}` runs a command the checker can\'t read (an encoded '
                                               'or standard-input command)'))
            elif how == 'encoded':
                indirect(inner, f'`{words[0]} -EncodedCommand`', ps)
            else:
                writes += shell_writes(inner, here, ps, depth + 1)
        elif name in ('eval', 'invoke-expression', 'iex'):
            indirect(' '.join(args), f'`{words[0]}`')
        elif name in ('start-process', 'saps', 'start'):
            named, positional = ps_params(args)
            positional = [p for p in positional if p]
            program = (named.get('filepath') or positional[:1] or [''])[0]
            rest = named.get('argumentlist', []) + named.get('args', []) + positional[1:]
            parts = [p for r in rest for p in (r.split(',') if powershell else [r])]
            for redirect in named.get('redirectstandardoutput', []) + named.get('redirectstandarderror', []):
                add(redirect, f'`{words[0]}` redirecting into {redirect}')
            if program:
                indirect(' '.join(f'"{p}"' if ' ' in p else p for p in [program] + parts), f'`{words[0]}`')
        elif name in ('xargs', 'parallel'):
            argv, i = [], 0
            while i < len(args):
                if args[i] in ('-I', '-n', '-L', '-P', '-s', '-d', '-E', '-a', '--arg-file', '--delimiter', '-j'):
                    i += 2
                elif args[i].startswith('-'):
                    i += 1
                else:
                    argv = unwrap(args[i:], None, powershell)
                    break
            if argv and classify(program_name(argv[0], powershell), argv[1:], powershell) == 'write':
                writes.append(('unplaced', '', f'`{name} {argv[0]}` runs a writer on names it reads while running'))
        elif name == 'find':
            roots = []
            for arg in args:
                if arg.startswith(('-', '(', '!')):
                    break
                roots.append(arg)
            writer = '-delete' in args
            for i, arg in enumerate(args):
                if arg in ('-exec', '-execdir', '-ok', '-okdir') and i + 1 < len(args):
                    argv = unwrap(args[i + 1:], None, powershell)
                    end = next((k for k, w in enumerate(argv) if w in (';', '\\;', '+')), len(argv))
                    writer = writer or (bool(argv) and classify(program_name(argv[0], powershell), argv[1:end],
                                                                 powershell) == 'write')
                elif arg in ('-fprint', '-fprint0', '-fprintf', '-fls') and i + 1 < len(args):
                    add(args[i + 1], f'`find {arg}` writing {args[i + 1]}')
            if writer:
                for root in roots or ['.']:
                    unplaced(root, f'`find` deleting or running a writer under {root}')
        elif name in CONTENT_WRITERS + ('export-csv', 'epcsv', 'export-clixml'):
            named, positional = ps_params(args)
            for target in [v for k in PS_TARGET for v in named.get(k, [])] or positional[:1]:
                add(target, f'`{words[0]}`{DELETING if name in ("clear-content", "clc") else " into "}{target}')
        elif name == 'truncate':
            files, size, skip = [], None, False
            for arg in args:
                if skip:
                    size, skip = arg, False
                elif arg in ('-s', '--size'):
                    skip = True
                elif arg.startswith('--size='):
                    size = arg.split('=', 1)[1]
                elif not arg.startswith('-'):
                    files.append(arg)
            for target in files:
                add(target, f'`{words[0]}`{DELETING if size in ("0", "-0") else " on "}{target}')
        elif name in POSIX_WRITERS + REMOVERS:
            named, positional = ps_params(args)
            for target in [v for k in PS_TARGET for v in named.get(k, [])] + positional:
                add(target, f'`{words[0]}`{DELETING if name in REMOVERS else " on "}{target}')
        elif name in COPIERS:
            named, positional = ps_params(args)
            targets = named.get('destination', []) + named.get('dest', [])
            if not targets and len(positional) > 1:
                targets = positional[-1:]  # the destination is the last argument
            for target in targets:
                add(target, f'`{words[0]}` into {target}')
        elif name in RENAMERS:
            # T1: the new name is a name in the source's folder, not a path from the working folder.
            named, positional = ps_params(args)
            sources = [v for k in PS_TARGET for v in named.get(k, [])]
            news = named.get('newname', [])
            if not sources:
                sources, positional = positional[:1], positional[1:]
            news = news or positional[:1]
            for source in sources:
                add(source, f'`{words[0]}`{MOVING}{source}')
                origin = expand(source)
                for new in news:
                    if '$' in origin or (not here and not is_absolute(origin)) or is_absolute(expand(new)):
                        add(new, f'`{words[0]}`{MOVING}{new}')
                    else:
                        add(posixpath.join(posixpath.dirname(absolute(origin, here or '')), slash(expand(new))),
                            f'`{words[0]}`{MOVING}{new}')
        elif name in MOVERS:
            named, positional = ps_params(args)
            for target in [v for k in PS_TARGET for v in named.get(k, [])] + positional:
                add(target, f'`{words[0]}`{MOVING}{target}')
        elif name == 'sed' and any(re.match(r'^-[A-Za-z]*i', a) or a.startswith('--in-place') for a in args):
            files, script_given, skip = [], False, False
            for arg in args:
                if skip:
                    skip = False
                elif arg in ('-e', '-f', '--expression', '--file'):
                    script_given = skip = True
                elif not arg.startswith('-'):
                    files.append(arg)
            suffix = in_place_suffix(args, 'sed')
            for target in files if script_given else files[1:]:
                add(target, f'an in-place edit (`sed -i`) of {target}')
                if suffix:
                    add(backup_name(target, suffix), f'the backup (`sed -i{suffix}`) of {target}')
        elif name in ('awk', 'gawk') and classify(name, args) == 'write':
            files, script_file, skip = [], False, False
            for arg in args:
                if skip:
                    skip = False
                elif arg in ('-i', '-v', '-F', '-f', '-l', '--include', '--assign', '--field-separator', '--file',
                             '--load'):
                    script_file = script_file or arg in ('-f', '--file')
                    skip = True
                elif not arg.startswith('-') and not re.match(r'^[A-Za-z_]\w*=', arg):
                    files.append(arg)
            for target in files if script_file else files[1:]:
                add(target, f'an in-place edit (`{name} -i inplace`) of {target}')
        elif name == 'dd':
            for arg in args:
                if arg.startswith('of='):
                    add(arg[3:], f'`dd` writing {arg[3:]}')
        elif name == 'ln':
            operands = [a for a in args if not a.startswith('-')]
            if len(operands) > 1:
                add(operands[-1], f'`ln` creating {operands[-1]}')
            elif operands:
                add(posixpath.basename(slash(operands[0]).rstrip('/')) or operands[0], '`ln` creating a link here')
        elif name == 'mklink':
            operands = [a for a in args if not a.startswith('/')]
            if operands:
                add(operands[0], f'`mklink` creating {operands[0]}')
        elif name == 'patch':
            patch_targets(args, inputs, here, expand, add, unplaced)
        elif name in ('tar', 'bsdtar') and classify('tar', args) == 'write':
            folder = next((a.split('=', 1)[1] for a in args if a.startswith('--directory=')), None)
            for i, arg in enumerate(args[:-1]):
                if arg in ('-C', '--directory'):
                    folder = args[i + 1]
            unplaced(folder or '.', f'`{words[0]}` extracting files into {folder or "the working folder"}')
        elif name == 'unzip' and classify('unzip', args) == 'write':
            folder = next((args[i + 1] for i, a in enumerate(args[:-1]) if a == '-d'), None)
            unplaced(folder or '.', f'`unzip` extracting files into {folder or "the working folder"}')
        elif name == 'expand-archive':
            named, positional = ps_params(args)
            folder = (named.get('destinationpath') or positional[1:2] or ['.'])[0]
            unplaced(folder, f'`{words[0]}` extracting files into {folder}')
        elif name == 'sort':
            for i, arg in enumerate(args):
                if arg in ('-o', '--output') and i + 1 < len(args):
                    add(args[i + 1], f'`sort -o` writing {args[i + 1]}')
                elif arg.startswith('--output='):
                    add(arg.split('=', 1)[1], f'`sort -o` writing {arg.split("=", 1)[1]}')
                elif re.fullmatch(r'-o.+', arg):
                    add(arg[2:], f'`sort -o` writing {arg[2:]}')
        elif name in ('curl', 'wget', 'invoke-webrequest', 'iwr', 'invoke-restmethod', 'irm'):
            web_targets(name, words[0], args, add, unplaced, powershell)
        elif name in INTERPRETERS and any(slash(expand(a)).endswith(('record.py', 'render_report.py')) for a in args):
            # Putten (2026-11-07): `R=".../record.py"; python -X utf8 -I "$R" batch ...` hid the record write, so the
            # current task never followed it.
            script = next(i for i, a in enumerate(args) if slash(expand(a)).endswith(('record.py', 'render_report.py')))
            rest = args[script + 1:]
            operands = [a for a in rest if not a.startswith('-')]
            if slash(expand(args[script])).endswith('record.py') and operands[:1] == ['offer']:
                files, verb, operands = [], (operands[1:2] or [''])[0], operands[2:]
                if '-h' in rest or '--help' in rest or verb not in OFFER_WRITES:
                    pass
                elif verb == 'derive':
                    folder = expand(operands[0]) if operands else ''
                    label = derive_label(folder, operands[1] if len(operands) > 1 else '')
                    resolved = folder and '$' not in folder and (here is not None or is_absolute(folder))
                    writes.append(('path', absolute(folder, here or ''), label) if resolved else
                                  ('ambiguous', folder, label))
                elif operands:
                    add(operands[0], f'`record.py offer {verb}` writing {operands[0]}')
            elif slash(expand(args[script])).endswith('record.py'):
                files = operands[1:2]  # record.py <verb> <file> ...
            else:
                files = [rest[i + 1] for i, a in enumerate(rest[:-1]) if a == '--output']
            for target in files:
                add(target, f'`{slash(expand(args[script])).rsplit("/", 1)[-1]}` writing {target}')
        elif name in INTERPRETERS:
            code = ''
            for i, arg in enumerate(args):
                if arg in ('-c', '-e', '--eval', '-E', '-r') and i + 1 < len(args):
                    code = args[i + 1]
                    break
            if name in ('perl', 'ruby') and any(re.match(r'^-[A-Za-z]*i', a) for a in args):
                suffix = in_place_suffix(args, name)
                for target in [a for a in plain if a != code][1 if not code else 0:]:
                    add(target, f'an in-place edit (`{name} -i`) of {target}')
                    if suffix:
                        add(backup_name(target, suffix), f'the backup (`{name} -i{suffix}`) of {target}')
                continue
            if not code and (not plain or plain[0] == '-'):
                code = '\n'.join(bodies)
            if code and CODE_WRITE.search(code):
                literals = [t for t in (expand(t) for t in path_literals(expand(code))) if '$' not in t]
                for target in literals:
                    add(target, f'inline {name} code writing {target}')
                if not literals and here is None:
                    writes.append(('ambiguous', '', f'inline {name} code that writes files'))
                elif not literals and here:
                    writes.append(('path', here, f'inline {name} code that writes files in {here}. The gate could not '
                                   f'tell which file it writes. For task records use `python -X utf8 -I "{RECORD_TOOL}"`; '
                                   'for other files use the Edit or Write tools'))
            module = next((args[i + 1] for i, a in enumerate(args[:-1]) if a == '-m'), None)
            if module and not code:
                rest = args[args.index('-m') + 2:]
                if classify(module.lower(), rest, powershell) == 'write':
                    named_places(f'{words[0]} -m {module}', rest)
        elif classify(name, args, powershell) == 'write':
            named_places(words[0], args)
    return writes


def pipeline_target(name: str, args: list[str]) -> bool:
    """Whether a PowerShell writer names its own place (a path argument; for a copy, its destination) instead of
    taking the paths from its pipeline input."""
    named, positional = ps_params(args)
    if any(named.get(k) for k in ('path', 'literalpath', 'filepath', 'pspath', 'lp')) or positional:
        return True
    return name in ('copy-item', 'cpi', 'cp', 'copy') and bool(named.get('destination') or named.get('dest'))


def in_place_suffix(args: list[str], name: str) -> str:
    """The backup suffix of an in-place edit: GNU `sed -i.bak` / `--in-place=.bak`, `perl -i.bak` / `-pi.bak`
    (everything after the `i` of the short-option cluster). '' when no backup is made."""
    for arg in args:
        if arg.startswith('--in-place=') and name == 'sed':
            return arg.split('=', 1)[1]
        found = re.match(r'^-[nrEsuz]*i(.*)$' if name == 'sed' else r'^-[acnpswlTtWX]*i(.*)$', arg)
        if found:
            return found.group(1)
    return ''


def backup_name(target: str, suffix: str) -> str:
    """The backup file of an in-place edit: the file name plus the suffix, or with `*` in the suffix replaced by the
    file's base name (GNU sed and perl)."""
    if '*' not in suffix:
        return target + suffix
    folder, _, base = slash(target).rpartition('/')
    made = suffix.replace('*', base)
    return made if '/' in made or not folder else folder + '/' + made


def patch_targets(args: list[str], inputs: list[str], here: str | None, expand: Callable[[str], str],
                  add: Callable[[str, str], None], unplaced: Callable[[str, str], None]) -> None:
    """The files `patch` writes: its file operand or -o, else the files the patch names (read from -i, the second
    operand or `<`), relative to -d or the working folder. A patch the checker can't read is unplaced (T1)."""
    folder, strip, files, patch_file, values = '', 0, [], '', iter(args)
    for arg in values:
        if arg in ('-d', '--directory'):
            folder = next(values, '')
        elif arg in ('-i', '--input'):
            patch_file = next(values, '')
        elif arg in ('-o', '--output'):
            add(next(values, ''), '`patch` writing its output')
        elif arg in ('-p', '--strip'):
            value = next(values, '0')
            strip = int(value) if value.isdigit() else 0
        elif re.fullmatch(r'-p\d+|--strip=\d+', arg):
            strip = int(re.sub(r'\D', '', arg))
        elif arg in ('-r', '--reject-file', '-B', '--prefix', '-z', '--suffix', '-D', '--ifdef', '-F', '--fuzz', '-V',
                     '--version-control'):
            next(values, '')
        elif not arg.startswith('-'):
            files.append(arg)
    if files[1:2] and not patch_file:
        patch_file = files[1]
    if files[:1]:
        add(files[0] if not folder else posixpath.join(slash(folder), files[0]), f'`patch` of {files[0]}')
        return
    patch_file = expand(patch_file or (inputs[0] if inputs else ''))
    base = absolute(expand(folder), here) if folder and here is not None else here
    named = []
    if patch_file and '$' not in patch_file and (here or is_absolute(patch_file)):
        try:
            named = patch_files(Path(absolute(patch_file, here or '')).read_text(encoding='utf-8', errors='replace'),
                                strip)
        except (OSError, ValueError):
            named = []
    if not named:
        unplaced(folder or '.', "`patch` applying a patch the checker can't read (save it as a file and pass it with -i)")
    for target in named:
        add(target if base is None else absolute(target, base), f'`patch` writing {target}')


def web_targets(name: str, shown: str, args: list[str], add: Callable[[str, str], None],
                unplaced: Callable[[str, str], None], powershell: bool) -> None:
    """The files a download writes: curl -o/-O/--output-dir/-D/-c, wget -O/-P/-o (or the working folder) and
    Invoke-WebRequest -OutFile (T1)."""
    if name in ('invoke-webrequest', 'iwr', 'invoke-restmethod', 'irm') or (powershell and name in ('curl', 'wget')):
        named, _ = ps_params(args)
        for target in named.get('outfile', []):
            add(target, f'`{shown}` downloading into {target}')
        return
    remote, folder, wrote, i = False, None, False, 0
    while i < len(args):
        arg, nxt = args[i], (args[i + 1] if i + 1 < len(args) else '')
        i += 1
        if name == 'curl' and arg in ('-o', '--output', '-D', '--dump-header', '-c', '--cookie-jar'):
            add(nxt, f'`curl {arg}` writing {nxt}')
            i += 1
        elif name == 'curl' and arg == '--output-dir':
            folder, i = nxt, i + 1
        elif name == 'curl' and re.fullmatch(r'-[A-Za-z]*O[A-Za-z]*|--remote-name(?:-all)?', arg):
            remote = True
        elif name == 'curl' and re.fullmatch(r'-o.+', arg):
            add(arg[2:], f'`curl -o` writing {arg[2:]}')
        elif name == 'wget' and arg in ('-O', '--output-document', '-o', '--output-file', '-a', '--append-output'):
            if nxt != '-':
                add(nxt, f'`wget {arg}` writing {nxt}')
            wrote, i = wrote or arg in ('-O', '--output-document'), i + 1
        elif name == 'wget' and arg.startswith(('--output-document=', '--output-file=')):
            value = arg.split('=', 1)[1]
            if value != '-':
                add(value, f'`wget` writing {value}')
            wrote = wrote or arg.startswith('--output-document=')
        elif name == 'wget' and re.fullmatch(r'-O.+', arg):
            if arg[2:] != '-':
                add(arg[2:], f'`wget -O` writing {arg[2:]}')
            wrote = True
        elif name == 'wget' and arg in ('-P', '--directory-prefix'):
            folder, i = nxt, i + 1
        elif name == 'wget' and arg.startswith('--directory-prefix='):
            folder = arg.split('=', 1)[1]
        elif name == 'wget' and arg == '--spider':
            wrote = True
    if (name == 'curl' and remote) or (name == 'wget' and not wrote) or folder:
        unplaced(folder or '.', f'`{shown}` downloading into {folder or "the working folder"}')


def shell_report_paths(command: str, cwd: str, powershell: bool = False) -> list[str]:
    """Resolve report-path arguments in a shell call using the gate's existing lexer, variable and cd conventions.

    This is a conservative, best-effort recogniser, not shell execution. Unknown variables or working directories
    cannot provide report evidence; approval then requires focused reconfirmation.
    """
    text, bodies = split_bodies(command)
    here: str | None = absolute(cwd, '') if cwd else None
    names: dict[str, str] = {}
    paths: list[str] = []

    def expand(value: str) -> str:
        def replace(match: re.Match[str]) -> str:
            return names.get(match.group(1), match.group(0))
        return re.sub(r'\$\{?(\w+)\}?', replace, value)

    for words, redirects in segments(lex(text, powershell)):
        if len(words) >= 3 and re.fullmatch(r'\$[A-Za-z_]\w*', words[0]) and words[1] == '=':
            names[words[0][1:]] = expand(words[2])  # PowerShell: $t = 'docs/plans/task'
            continue
        while words and (re.match(r'^[A-Za-z_]\w*=', words[0]) or words[0] in WRAPPER_VALUES or words[0] in KEYWORDS):
            assignment = re.match(r'^([A-Za-z_]\w*)=(.*)$', words[0])
            if assignment:
                names[assignment.group(1)] = expand(assignment.group(2))
            words = words[1:]
        if not words:
            continue
        name = re.sub(r'\.exe$', '', slash(words[0]).rsplit('/', 1)[-1].lower())
        args = words[1:]
        if name in CD_COMMANDS:
            plain = [arg for arg in args if not arg.startswith('-')]
            if plain and plain[-1] != '-':
                target = expand(plain[-1])
                if '$' in target or (here is None and not is_absolute(target) and not target.startswith('~')):
                    here = None
                else:
                    here = absolute(target, here or '')
            continue
        for arg in args + redirects:
            # A whole argument, or a path inside one: `python -c "open('plan-r1.html')"`, `bash -c "cat ..."`.
            # A quoted path may contain spaces, so the whole argument is tried too; only existing reports count later.
            whole = [arg] if arg.lower().endswith('.html') else []
            pieces = whole + (PATH_PIECE.findall(arg) if not whole or re.search(r'\s', arg) else [])
            paths += [p for p in (resolve_piece(piece, expand, here) for piece in pieces) if p]
    for body in bodies:  # heredoc and here-string bodies: audit 2026-11-05, `python - <<'EOF' ... open('...html')`
        paths += [p for p in (resolve_piece(piece, expand, here) for piece in PATH_PIECE.findall(body)) if p]
    return paths


PATH_PIECE = re.compile(r"""[^\s"'`;|&<>()=,\[\]{}]+\.html\b""", re.I)


def resolve_piece(piece: str, expand: Callable[[str], str], here: str | None) -> str | None:
    """An absolute path for a report-like piece, or None when a variable or the working folder is unknown."""
    target = expand(piece)
    if '$' in target or not target.lower().endswith('.html'):
        return None
    if here is None and not is_absolute(target) and not target.startswith('~'):
        return None
    return absolute(target, here or '')


def targets_of(event: dict[str, Any]) -> list[tuple[str, str, str]]:
    tool, data, cwd = event.get('tool_name') or '', event.get('tool_input') or {}, str(event.get('cwd') or '')
    if tool in SHELLS:
        return shell_writes(str(data.get('command', '')), cwd, tool == 'PowerShell')
    if tool in EDIT_TOOLS:
        path = str(data.get('file_path') or data.get('notebook_path') or '')
        return [('path', absolute(path, cwd), f'editing {path}')] if path else []
    if tool.startswith('mcp__') and MCP_WRITE.search(tool.rsplit('__', 1)[-1]):
        paths = [str(data[k]) for k in MCP_PATH_KEYS if isinstance(data.get(k), str) and data[k].strip()]
        paths = [re.sub(r'^file:/{2,3}', '', p) for p in paths if '://' not in p or p.startswith('file:')]
        if paths:
            return [('path', absolute(p, cwd), f'the MCP tool {tool} on {p}') for p in paths]
        return [('mcp', absolute(cwd, '') if cwd else '', f'the MCP tool {tool}')]
    return []


def report_operation(command: str, powershell: bool) -> bool:
    """render_report.py asked to validate input or write a report (--validate-input/--output, or their argparse
    abbreviations). Help and the read-only --check stay outside."""
    for words, _redirects in segments(lex(split_bodies(command)[0], powershell)):
        names = [slash(word).rsplit('/', 1)[-1].lower() for word in words]
        if 'render_report.py' not in names:
            continue
        options = [word.split('=', 1)[0] for word in words[names.index('render_report.py') + 1:]]
        if any(option in ('-h', '--help') for option in options):
            continue
        if any(len(option) >= 3 and '--validate-input'.startswith(option) or
               len(option) >= 4 and '--output'.startswith(option) for option in options):
            return True
    return False


# Placement for the other-worktree check (approval.another_worktree): a write whose destination is known only at run
# time, or that another program performs. Before 2.16 this read the command with its own quote-blind splitting and
# shlex; it now reads lex's segments, so `;`, `&` and `|` inside quotes no longer split a command.
RUN_TIME = r'(?:\$|%\w+%|`)'
RUN_TIME_REDIRECT = re.compile(r'>\s*(?!\$null(?:[\s;&|)]|$))\S*' + RUN_TIME, re.I)
SCRIPT_RUN = re.compile(r'\b(bash|sh|zsh|dash|pwsh|powershell)(?:\.exe)?[ \t]+((?:-\S+[ \t]+)*)([^\s;&|]+)', re.I)
SOURCE_RUN = re.compile(r'(?:^|[;&|])[ \t]*(?:source[ \t]+|\.[ \t]+|&[ \t]*)([^\s;&|]+)')
INLINE_RUN = re.compile(r'\b(?:python3?|py|node|ruby|perl)(?:\.exe)?\b', re.I)
INLINE_FLAG = re.compile(r'\s-[ce]\s')
WRITE_API = re.compile(r'\.write\(|write_text|write_bytes|writeFile|appendFile|open\([^)\n]{0,400}[\'"][wax+]|unlink|'
                       r'remove\(|rmdir|rename\(|replace\(|shutil\.|rmSync|copyFile|truncate\(|File\.write|IO\.write',
                       re.I)
INDIRECT_LIMIT = 200_000  # characters; a longer command counts as one the checker can't place


def indirect_write(command: str) -> bool:
    """A script run by a shell (`bash x.sh`, `source x.sh`, `. ./x.ps1`, not `sh -n`) or inline interpreter code (-c,
    -e) that calls a file-writing API later on its line. Linear in the command's length (R4: the former single pattern
    backtracked for seconds on a 15 KB `python -c` command)."""
    import bisect
    if len(command) > INDIRECT_LIMIT:
        return True
    for line in command.split("\n"):
        for found in SCRIPT_RUN.finditer(line):
            options = found.group(2).split()
            if found.group(1).lower() in ("bash", "sh", "zsh", "dash") and options[:1] == ["-n"]:
                continue
            if re.search(r'\.(?:sh|ps1)\b', found.group(3), re.I):
                return True
        if any(re.search(r'\.(?:sh|ps1)\b', m.group(1), re.I) for m in SOURCE_RUN.finditer(line)):
            return True
        writes = [m.start() for m in WRITE_API.finditer(line)]
        if not writes:
            continue
        flags = [m.end() for m in INLINE_FLAG.finditer(line)]
        breaks = [m.start() for m in re.finditer(r'[;&|]', line)]
        for found in INLINE_RUN.finditer(line):
            at = bisect.bisect_left(flags, found.end() + 4)  # the first flag (`\s-c\s`, 4 characters) after the name
            if at == len(flags):
                break
            stop = bisect.bisect_left(breaks, found.end())
            if (stop == len(breaks) or breaks[stop] > flags[at] - 4) and writes[-1] >= flags[at]:
                return True
    return False


WORD = r'''(?:'[^']*'|"(?:[^"\\]|\\.)*"|[^\s'";&|<>`]+)'''
QUIET_DOUBLE_QUOTED = r'''"(?:[^"\\$`]|\\.|\$(?!\())*"'''
COMMIT_MESSAGE = re.compile(r'((?:\A|(?<=[;&|(\n]))[ \t]*(?:\S*[\\/])?git(?:\.exe)?(?:[ \t]+' + WORD + r')*?[ \t]+commit\b'
                            r'(?:[ \t]+' + WORD + r')*?[ \t]+(?:-[a-zA-Z]*m|--message)(?:=|[ \t]+))'
                            r"('[^']*'|" + QUIET_DOUBLE_QUOTED + ')')
ON_DEVICE = re.compile(r'\badb(?:\.exe)?(?:\s+-[sHPt]\s+\S+|\s+-[deg])*\s+shell\b(?:[^;&|\n>$`]|\$(?!\())*', re.I)
DATA_ONLY_HEREDOC = re.compile(
    r'''\A\s*(?:(?:python3?|py)(?:\.exe)?(?:\s+-X\s+\S+|\s+-[A-Za-z]+)*\s+["']?[^\s;&|<>'"`]*record\.py["']?'''
    r'''|git(?:\s+-C\s+''' + WORD + r''')?\s+commit\b(?:\s+-[\w-]+)*\s+-F\s*-)'''
    r'''(?:\s+(?:'[^']*'|''' + QUIET_DOUBLE_QUOTED + r'''|[^\s;&|<>`'"]+))*?\s*<<-?\s*(?P<quote>['"]?)\w+['"]?\s*\Z''')


def placed_text(command: str) -> str:
    """The command as the placement checks read it: a commit message and what `adb shell` runs on the device are not
    places on this machine, and a heredoc body is left out only when one record.py call or `git commit -F -` reads
    it as data."""
    text, bodies = split_bodies(command)
    reader = DATA_ONLY_HEREDOC.match(text) if bodies and "$(" not in text and not HERE_STRING.search(command) \
        else None
    data_only = reader is not None and (bool(reader["quote"]) or not any("$(" in b or "`" in b for b in bodies))
    for _ in range(8):
        blanked = COMMIT_MESSAGE.sub(r"\1''", text)
        if blanked == text:
            break
        text = blanked
    text = ON_DEVICE.sub("adb shell", text)
    return text if data_only or not bodies else text + "\n" + "\n".join(bodies)


def program_and_arguments(words: list[str]) -> tuple[str, list[str]]:
    """The program a simple command runs and its arguments: wrappers (`sudo`, `env -i`, `timeout 5` ...), keywords
    and variable assignments skipped (unwrap), the program as its file name in lower case (program_name)."""
    words = unwrap(words)
    if not words:
        return "", []
    return program_name(words[0]), words[1:]


def operands(program: str, args: list[str]) -> list[str]:
    """The arguments that name files, with option values left out."""
    values = VALUE_OPTIONS.get(program, set())
    found, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg in values:
            skip = True
        elif not arg.startswith("-"):
            found.append(arg)
    return found[1:] if program in FIRST_IS_NOT_A_FILE else found


def sed_files(args: list[str]) -> list[str]:
    """sed's file operands: with -e or -f every operand is a file, else the first operand is the script."""
    found = operands("sed", args)
    scripted = any(re.match(r'^-[a-zA-Z]*[ef]$', a) or a.startswith(("--expression", "--file")) for a in args)
    return found if scripted else found[1:]


def git_subcommand(args: list[str]) -> str:
    skip = False
    for arg in args:
        if skip:
            skip = False
        elif arg in ("-C", "-c"):
            skip = True
        elif not arg.startswith("-"):
            return arg.lower()
    return ""


def git_folder_at_run_time(args: list[str]) -> bool:
    """git -C <folder> with a folder known only at run time, running a subcommand that may write."""
    folder = any(a == "-C" and i + 1 < len(args) and re.search(RUN_TIME, args[i + 1]) for i, a in enumerate(args))
    return bool(folder) and git_subcommand(args) not in GIT_READS


def cannot_place(command: str) -> bool:
    """A write the checker can't place: its destination is known only at run time, or another program performs it."""
    if RUN_TIME_REDIRECT.search(command) or indirect_write(command):
        return True
    segments = [program_and_arguments(segment.words) for segment in parse(command, False)]
    writes_later = False
    for program, args in reversed(segments):
        plain = [a for a in args if not a.startswith("-")]
        run_time = [bool(re.search(RUN_TIME, a)) for a in plain]
        files = operands(program, args)
        if program in EVERY_ARGUMENT and any(re.search(RUN_TIME, a) for a in files):
            return True
        if program == "sed" and any(re.match(r'^-[a-zA-Z]*i', a) or a.startswith("--in-place") for a in args) \
                and any(re.search(RUN_TIME, a) for a in sed_files(args)):
            return True
        if program in LAST_ARGUMENT and run_time and run_time[-1]:
            return True
        if program in FIRST_ARGUMENT:
            named = [args[i + 1] for i, a in enumerate(args[:-1]) if a.lower() in ("-path", "-literalpath", "-filepath")]
            named += [a.split(":", 1)[1] for a in args if re.match(r'^-(?:path|literalpath|filepath):', a, re.I)]
            if any(re.search(RUN_TIME, a) for a in (named or plain[:1])):
                return True
        if program == "git" and git_folder_at_run_time(args):
            return True
        if program in CD_COMMANDS and any(run_time) and writes_later:
            return True
        if program == "xargs" and plain and program_and_arguments(plain)[0] in WRITE_PROGRAMS:
            return True
        if program == "find" and re.search(r'-(?:delete)\b', " ".join(args)):
            return True
        if program == "find":
            for i, a in enumerate(args):
                if a in ("-exec", "-execdir", "-ok") and i + 1 < len(args) and \
                        program_and_arguments(shell_words(args[i + 1]))[0] in WRITE_PROGRAMS:
                    return True
        reads_only = program == "git" and git_subcommand(args) in GIT_READS
        writes_later = writes_later or (program in WRITE_PROGRAMS and not reads_only)
    return False
