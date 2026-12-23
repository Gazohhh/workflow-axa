"""The optional Clockify and Salt tracker (docs/plans/2026-12-21-auto-time-and-task-logging).

hooks/tracker.py puts the hooks folder on sys.path and imports this package by name, as the other hooks do with `lib`.

- config.py      the machine's tracking settings (read through settings.py), the key and the folders
- state.py       the tracker's own state file, its lock and its atomic save
- clockify.py    the Clockify client: every call limited by one budget, no redirects, the key only in a header
- tasks.py       a task's name and phase from its folder, and the project a working folder maps to
- approval_link.py the one place that imports hooks/approval.py (the current task, and later the offer check)
- engine.py      what to do on each hook event
"""
