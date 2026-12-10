"""The hooks' shared library (audit 2026-12, A1/A2/A3/A6).

Each hook script puts its own folder first on sys.path and imports this package by name (`from lib import shell`):
hooks run as `python -I hooks/<name>.py`, and -I leaves the script's folder off sys.path, so the import needs that
one explicit entry. Every module here is typed throughout (tests/test_static_checks.py checks the annotations).

- types.py      the shared shapes: Target, Fact, Segment and the TypedDicts of events, scan state and offers
- paths.py      path spelling, `canonical`, containment (`Project`)
- state.py      the signed cache, the signing key and the hook log
- shell.py      the one tokenizer, the one command table, `shell_writes`, `targets_of`, `cannot_place`
- transcript.py the owner's turns and words, stop/continue, the incremental transcript reader
- session.py    `scan`: the session state (workflow active, current task, latest words)
- checks.py     the kept non-approval checks: bulk deletes, installs, required reads, style cues
"""
