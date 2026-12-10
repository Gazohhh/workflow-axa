"""The one command table of the hooks (audit 2026-12, A2): which programs only read, which git subcommands only read,
which words wrap another command, which programs write and through which arguments, and which run project code.

Pure data with no imports, so approval.py's fast path reads it before any heavy import; lib/shell.py builds its
parsing on it. Before 2.16 these lists were kept three times (read-only git, wrappers) and twice (removers, copiers,
movers) in phase_gate.py and approval.py.
"""
from __future__ import annotations

# --- Programs approval.py's fast path allows before parsing anything: a command made only of plain words (no quotes
# that matter, no operators, no variables) that runs one of these is a read. `find` and `rg` are read-only unless one
# of their writing options is given (FAST_FIND_WRITES, `rg --pre`).
FAST_READ_PROGRAMS = frozenset((
    "ls", "cat", "head", "tail", "grep", "rg", "find", "wc", "pwd", "dir", "get-childitem", "gci", "get-content", "gc",
    "select-string", "sls", "test-path", "get-item", "get-location", "resolve-path"))
FAST_FIND_WRITES = ("-exec", "-ok", "-delete", "-fprint", "-fls")
# `git branch` lists with only these options.
GIT_BRANCH_LIST = frozenset(("--list", "-l", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose",
                             "--show-current", "--no-color"))

# --- Git subcommands that only read. The fast path allows only the first group.
GIT_READS_FAST = frozenset(("status", "log", "diff", "show", "rev-parse", "ls-files"))
GIT_READS = GIT_READS_FAST | frozenset((
    "blame", "grep", "ls-tree", "cat-file", "describe", "shortlog", "rev-list", "for-each-ref", "name-rev",
    "merge-base", "help", "version"))
# Git subcommands that write (shell_writes: approval needs an offer that lists `git <sub>`); reset, clean, checkout,
# stash, branch and worktree write only with some arguments (lib/shell.py git_writes).
GIT_WRITES = ('commit', 'push', 'merge', 'apply', 'cherry-pick', 'rebase', 'revert', 'am', 'pull', 'rm', 'mv', 'restore',
              'switch')

# --- Wrappers: a word that runs the command after it, with the options of its own that take a value, and how many
# operands of its own come first (a duration, lock file, mask or priority). Shell keywords before a command are skipped
# the same way.
WRAPPER_VALUES: dict[str, set[str]] = {
    'sudo': {'-u', '-g', '-h', '-p', '-C', '-D', '-r', '-t', '-U', '-T', '--user', '--group', '--host', '--prompt',
             '--chdir', '--role', '--type', '--other-user', '--command-timeout'},
    'doas': {'-u', '-C'}, 'command': set(), 'builtin': set(), 'exec': {'-a'}, 'nohup': set(),
    'time': {'-f', '-o', '--format', '--output'}, 'env': {'-u', '--unset', '-C', '--chdir', '-S', '--split-string'},
    'nice': {'-n', '--adjustment'}, 'ionice': {'-c', '-n', '-p', '-P', '-u', '--class', '--classdata'},
    'timeout': {'-s', '-k', '--signal', '--kill-after'}, 'stdbuf': {'-i', '-o', '-e', '--input', '--output', '--error'},
    'busybox': set(), 'chronic': set(), 'unbuffer': set(), 'setsid': set(), 'caffeinate': set(),
    'flock': {'-w', '--timeout', '-E', '--conflict-exit-code'}, 'watch': {'-n', '--interval'},
    'taskset': set(), 'chrt': set(), 'npx': {'-p', '--package'}, 'bunx': set(), 'pnpx': set(), 'winpty': set(),
}
WRAPPER_OPERANDS = {'timeout': 1, 'flock': 1, 'taskset': 1, 'chrt': 1}
KEYWORDS = ('then', 'do', 'else', 'elif', 'if', 'while', 'until', '!', '&')

# --- Writers by name: (role, position). The role picks shell_writes' reading of the arguments: remove (each operand
# is deleted), copy (the last operand, or -Destination, receives), move, rename (the new name lands in the source's
# folder), content (PowerShell -Path or the first operand is written), posix (each operand is written), other (a
# branch of its own in shell_writes, or the deny-by-default reading). The position says which arguments name a
# written file when cannot_place looks for one known only at run time: every operand, the last, or the first.
WRITERS: dict[str, tuple[str, str]] = {
    'rm': ('remove', 'every'), 'del': ('remove', 'every'), 'erase': ('remove', 'every'), 'rd': ('remove', 'every'),
    'rmdir': ('remove', 'every'), 'remove-item': ('remove', 'every'), 'ri': ('remove', 'every'),
    'unlink': ('remove', 'every'), 'shred': ('remove', 'every'),
    'cp': ('copy', 'last'), 'copy': ('copy', 'last'), 'copy-item': ('copy', 'last'), 'cpi': ('copy', 'last'),
    'install': ('copy', 'last'), 'rsync': ('copy', 'last'),
    'mv': ('move', 'last'), 'move': ('move', 'last'), 'move-item': ('move', 'last'), 'mi': ('move', 'last'),
    'ren': ('rename', 'every'), 'rename': ('rename', 'every'), 'rename-item': ('rename', 'every'),
    'rni': ('rename', 'every'),
    'set-content': ('content', 'first'), 'sc': ('content', 'first'), 'add-content': ('content', 'first'),
    'ac': ('content', 'first'), 'out-file': ('content', 'first'), 'tee-object': ('content', 'first'),
    'clear-content': ('content', 'every'), 'clc': ('content', 'every'), 'new-item': ('content', 'every'),
    'ni': ('content', 'every'),
    'tee': ('posix', 'every'), 'touch': ('posix', 'every'), 'truncate': ('posix', 'every'), 'mkdir': ('posix', 'every'),
    'md': ('posix', 'every'),
    'dd': ('other', 'every'), 'chmod': ('other', 'every'), 'chown': ('other', 'every'),
    'ln': ('other', 'last'), 'mklink': ('other', 'last'), 'xcopy': ('other', 'last'), 'robocopy': ('other', 'last'),
}


def writers(role: str) -> tuple[str, ...]:
    """The writer names of one role, in table order."""
    return tuple(name for name, (each, _) in WRITERS.items() if each == role)


def positioned(position: str) -> frozenset[str]:
    """The writer names whose written files are at one argument position."""
    return frozenset(name for name, (_, each) in WRITERS.items() if each == position)


REMOVERS = writers('remove')
COPIERS = writers('copy')
MOVERS = writers('move')
RENAMERS = writers('rename')
CONTENT_WRITERS = writers('content')
POSIX_WRITERS = writers('posix')
EVERY_ARGUMENT = positioned('every')
LAST_ARGUMENT = positioned('last')
FIRST_ARGUMENT = positioned('first')
# Options whose value is not a file, per writer, and writers whose first operand is not a file (a mode or owner).
VALUE_OPTIONS = {"sed": {"-e", "-f", "--expression", "--file"}, "truncate": {"-s", "--size", "-r", "--reference"},
                 "touch": {"-d", "-t", "-r", "--date", "--reference"}, "mkdir": {"-m", "--mode"}, "md": {"-m"},
                 "install": {"-m", "-o", "-g", "--mode", "--owner", "--group"}}
FIRST_IS_NOT_A_FILE = {"chmod", "chown"}
# PowerShell writers that take the paths they act on from pipeline input when no path argument is given.
PIPELINE_WRITERS = frozenset(name for name, (role, _) in WRITERS.items()
                             if role in ('remove', 'copy', 'move', 'rename', 'content')
                             and name not in ('unlink', 'shred', 'install', 'rsync', 'tee-object', 'rename'))

# --- Folder changes, shells and interpreters.
CD_COMMANDS = ('cd', 'pushd', 'chdir', 'set-location', 'push-location', 'sl')
SUBSHELLS = ('bash', 'sh', 'zsh', 'powershell', 'pwsh', 'cmd')
INTERPRETERS = ('python', 'python3', 'py', 'node', 'deno', 'bun', 'ruby', 'php', 'perl')
# What cannot_place counts as a program that may write when xargs or find -exec runs it.
WRITE_PROGRAMS = EVERY_ARGUMENT | LAST_ARGUMENT | FIRST_ARGUMENT | {"sed", "git"} | set(SUBSHELLS) | set(INTERPRETERS)

# --- Programs that only read (PowerShell verbs such as Get-* are read by a pattern in lib/shell.py, PS_READ).
READ_PROGRAMS = frozenset('''
    ls ll la dir vdir cat tac head tail less more grep egrep fgrep rg ag ack wc pwd echo printf diff diff3 sdiff cmp comm
    file stat du df which whereis where type test [ [[ ]] true false : uniq cut tr jq tree realpath readlink dirname
    basename date whoami id hostname uname printenv sleep exit return set unset export local declare typeset readonly
    shift wait trap ps sha1sum sha256sum sha512sum md5sum cksum b2sum base32 base64 od hexdump nl column join paste fold
    fmt rev strings seq yes expr bc dc numfmt nproc getconf locale tput clear history alias unalias hash help man info
    apropos findstr fc cls ver tasklist systeminfo chcp let shopt popd dirs jobs fg bg disown logout for in done fi esac
    case function param try catch finally throw break continue open xdg-open explorer invoke-item ii
    set-strictmode set-psdebug set-alias set-variable new-variable remove-variable clear-variable import-module
    pop-location push-location gci gc gi gl gm gps gsv sls select where foreach % ? ft fl fw measure group
    lsof netstat ping nslookup dig uptime free top htop nvidia-smi mktemp
'''.split())
# Runners: they run project code or tools, so their operands are inputs (a residual limit, docs/RULE-CONTRACTS.md).
RUNNERS = frozenset('''
    npm yarn pnpm bun make cmake ctest ninja meson cargo go dotnet gradle gradlew mvn mvnw ant sbt pytest py.test tox nox
    jest vitest mocha ava karma tsc tsx ts-node playwright cypress rake bundle mix swift swiftc kotlin kotlinc java
    rustc gcc g++ clang clang++ cc c++ msbuild uv poetry pipenv pdm hatch rye flutter dart elixir lua rscript julia
    phpunit rspec mypy pyright flake8 pylint eslint stylelint ruff unittest doctest docker podman docker-compose
    kubectl deno json.tool timeit cprofile pdb http.server venv
'''.split())
# Read-only unless one of these options (or, for the last four, arguments) is given; patterns as text.
WRITES_WITH = {
    'gofmt': r'-w$', 'autopep8': r'-i$|--in-place$', 'yapf': r'-i$|--in-place$', 'clang-format': r'-i$',
    'prettier': r'--write$|-w$', 'shfmt': r'-w$|--write$', 'eslint': r'--fix', 'stylelint': r'--fix',
    'biome': r'--write$|--apply|--fix$', 'rubocop': r'-a$|-A$|--autocorrect', 'ruff': r'--fix$|--fix=',
    'sed': r'-[A-Za-z]*i|--in-place', 'sort': r'-o|--output',
    'curl': r'-[A-Za-z]*[oODc]|--output|--remote-name|--dump-header|--cookie-jar|--create-dirs',
    'awk': r'-i$|-iinplace|--include', 'gawk': r'-i$|-iinplace|--include',
    'tar': r'-?[A-Za-z]*x[A-Za-z]*$|--extract$|--get$', 'find': r'-delete$|-exec|-ok|-fprint|-fls$',
}
# Writers unless one of these options is given.
WRITES_UNLESS = {'black': r'--check$|--diff$', 'rustfmt': r'--check$', 'isort': r'--check|--diff$|-c$',
                 'unzip': r'-[ltvZp]$|-[A-Za-z]*[ltvZp][A-Za-z]*$'}
# (program, subcommand): writes unless one of these options is given.
SUBCOMMAND_WRITES = {('ruff', 'format'): r'--check$|--diff$', ('cargo', 'fmt'): r'--check$', ('go', 'fmt'): r'(?!)',
                     ('dotnet', 'format'): r'--verify-no-changes$', ('terraform', 'fmt'): r'-check$',
                     ('npm', 'pkg'): r'(?!)'}
