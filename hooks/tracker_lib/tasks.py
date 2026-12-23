"""A task's name and phase, read from its folder, and the Clockify project a working folder maps to."""
from __future__ import annotations

import re
from pathlib import Path

ACTIVE = "active"
DELIVERED = "delivered"
PAUSED = "paused"
CANCELLED = "cancelled"
PHASES = {"closed": DELIVERED, "paused": PAUSED, "stopped": PAUSED, "blocked": PAUSED, "cancelled": CANCELLED}
PHASE_LINE = re.compile(r"^[ \t]*[-*][ \t]*Updated\s*/\s*phase[ \t]*:[ \t]*(.*)$", re.M | re.I)
HEADING = re.compile(r"^#[ \t]+(.+?)[ \t]*#*[ \t]*$", re.M)
DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}-")
NAME_LIMIT = 100
DONE_LIMIT = 300
GOAL_SECTION = re.compile(r"^##[ \t]+Goal and acceptance[ \t]*$", re.M | re.I)
ACCEPTANCE_LINE = re.compile(r"^[ \t]*Acceptance[ \t]*:[ \t]*(.+)$", re.M | re.I)


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def phase_of(folder: Path) -> str:
    """The task's phase from the leading word of the checkpoint's phase line, after the date: `closed` is delivered;
    `paused`, `stopped` and `blocked` are paused; `cancelled` is cancelled. Anything else, or a line that cannot be
    read, is active. An agent writes that line, so a wrong word can move a card or stop a timer (agreement 2, R4)."""
    found = PHASE_LINE.search(read(folder / "PLAN.md"))
    if not found:
        return ACTIVE
    value = found.group(1)
    after = value.split(";", 1)[1] if ";" in value else ""
    word = re.match(r"\s*([A-Za-z]+)", after)
    return PHASES.get(word.group(1).lower(), ACTIVE) if word else ACTIVE


def name_of(folder: Path) -> str:
    """The task's name: the first heading of PLAN.md, else the folder name without its date. One line, at most 100
    characters. This is all a Clockify description holds."""
    found = HEADING.search(read(folder / "PLAN.md"))
    name = " ".join(found.group(1).split()) if found else ""
    name = name if name.isprintable() else ""
    return (name or DATE_PREFIX.sub("", folder.name).replace("-", " "))[:NAME_LIMIT].strip()


def done_when(folder: Path) -> str:
    """The task's "done when" line: the first `Acceptance:` line under `## Goal and acceptance` in PLAN.md, as one clean
    line of at most 300 characters, or an empty string. It goes on the Salt card only, never to Clockify."""
    text = read(folder / "PLAN.md")
    start = GOAL_SECTION.search(text)
    if not start:
        return ""
    section = re.split(r"^##[ \t]", text[start.end():], maxsplit=1, flags=re.M)[0]
    found = ACCEPTANCE_LINE.search(section)
    if not found:
        return ""
    clean = "".join(ch for ch in found.group(1) if ch.isprintable() or ch.isspace())
    return " ".join(clean.split())[:DONE_LIMIT]


def project_name(cwd: str, folder_map: dict[str, str], default: str | None) -> str | None:
    """The Clockify project for a working folder. A map keyword matches when it sits, case-insensitively, inside a
    folder name of the path; the deepest folder wins. No match means the default project (None when there is none)."""
    parts = [part.lower() for part in Path(cwd or "").parts]
    for part in reversed(parts):
        for keyword, project in folder_map.items():
            if keyword.lower() in part:
                return project
    return default
