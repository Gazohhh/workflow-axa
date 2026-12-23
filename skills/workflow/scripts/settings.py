#!/usr/bin/env python3
"""The machine's workflow-axa settings: `~/.workflow-axa/settings.json` (REDESIGN.md §3.6, contract C-CSS-1).

This is the only code that reads the file. It holds three settings:
- the CSS switch, `{"css": "on"}` or `{"css": "off"}`: a missing or unreadable file, invalid JSON, a non-object or any
  other value means **off**; a project can only be stricter: a line `css: never` in its DESIGN.md (root or docs/) turns
  it off there; `on` lets an approved change include styling; DESIGN.md defines what counts as styling;
- the default debate depth of /spar, `{"spar": {"default_depth": ...}}`: quick, normal, thorough or a
  whole number from 1 (the old names standard and deep mean normal and thorough); missing means normal, an invalid
  saved value means normal with a notice. A depth named in
  the /spar command overrides it without saving.
- the tracker's settings, `{"tracking": {...}}`: a service with no entry is not connected and nothing contacts it; an
  entry whose mode can't be read means ask. `read()` still returns only the CSS value; `tracking()` reads this part.

usage:
  settings.py show [--root PROJECT]        print the machine setting and, with --root, the effective one
  settings.py css on|off                  change the machine setting (the owner runs this, or approves it)
  settings.py init                        create the file with css off, only when it does not exist yet
  settings.py spar depth <depth>          change the default /spar depth (the owner runs this, or asks for it)
  settings.py tracking clockify|salt ask|auto|off   connect a service and choose its mode (off disconnects it)
  settings.py tracking parallel follow|single       how parallel workflow runs are timed in Clockify
  settings.py tracking map <keyword> <project>      a working-folder keyword and its Clockify project
  settings.py tracking default <project>            the Clockify project for any other folder
  settings.py tracking board <page id>              the Salt Tasks board

`--file PATH` (or WORKFLOW_AXA_SETTINGS) points at another settings file, for tests. Changing the setting is a
protected operation: in a workflow session the hook allows an agent to run `css on|off` only after the owner's Yes to
that exact question. The `tracking` commands are owner-only: the hook refuses them in a workflow session, so the owner
types them in a terminal.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

VALUES = ("on", "off")
DEFAULT = {"css": "off"}
DEPTHS = ("quick", "normal", "thorough")
OLD_DEPTHS = {"standard": "normal", "deep": "thorough"}
DEPTH_HELP = "quick, normal, thorough or a whole number from 1 to 999999"
WHOLE = re.compile(r"[1-9][0-9]{0,5}")
NEVER = re.compile(r"^\s*(?:[-*]\s*)?css\s*:\s*never\b", re.I | re.M)
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
TRACK_SERVICES = ("clockify", "salt")
TRACK_MODES = ("ask", "auto")
TRACK_PARALLEL = ("follow", "single")
TRACK_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}")


def settings_path(explicit: str | os.PathLike | None = None) -> Path:
    if explicit:
        return Path(explicit)
    if os.environ.get("WORKFLOW_AXA_SETTINGS"):
        return Path(os.environ["WORKFLOW_AXA_SETTINGS"])
    return Path.home() / ".workflow-axa" / "settings.json"


def read(path: Path | None = None) -> dict:
    """The machine settings, every unknown or broken value replaced by its safe default (off)."""
    try:
        data = json.loads((path or settings_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return dict(DEFAULT)
    if not isinstance(data, dict):
        return dict(DEFAULT)
    css = data.get("css")
    return {"css": css if css in VALUES else "off"}


def tracking_text(value, limit: int = 100) -> str | None:
    """A name for the tracker (a keyword, a Clockify project): one line of printable text, trimmed, 1 to `limit`
    characters. Anything else is None."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text if 0 < len(text) <= limit and text.isprintable() else None


def tracking_board(value) -> str | None:
    """A Salt page id: letters, digits and . _ : - only, at most 128 characters."""
    text = value.strip() if isinstance(value, str) else ""
    return text if TRACK_ID.fullmatch(text) else None


def tracking_part(path: Path | None = None) -> dict:
    """The raw `tracking` object of the file, or {} when it is missing, unreadable or not an object."""
    try:
        data = json.loads((path or settings_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return {}
    part = data.get("tracking") if isinstance(data, dict) else None
    return part if isinstance(part, dict) else {}


def tracking(path: Path | None = None) -> dict:
    """The tracker's settings (R1, R2, A9) with every unusable value replaced by its safe default; never raises.
    A service with no entry is "off" (not connected, never contacted). An entry that is an object whose mode can't be
    read means "ask". An entry that is not an object is damaged and counts as "off". `parallel` is "follow" unless
    "single". `map` is the folder keyword to Clockify project map, `default` the project for any other folder and
    `board` the Salt Tasks board page id (None when missing or unusable)."""
    part = tracking_part(path)
    out: dict = {}
    for service in TRACK_SERVICES:
        entry = part.get(service)
        if not isinstance(entry, dict):
            out[service] = "off"
        else:
            out[service] = entry["mode"] if entry.get("mode") in TRACK_MODES else "ask"
    out["parallel"] = "single" if part.get("parallel") == "single" else "follow"
    raw_map = part.get("map")
    names = ((tracking_text(k), tracking_text(v)) for k, v in (raw_map.items() if isinstance(raw_map, dict) else ()))
    out["map"] = {k: v for k, v in names if k and v}
    out["default"] = tracking_text(part.get("default"))
    out["board"] = tracking_board(part.get("board"))
    return out


def depth_value(value) -> str | None:
    """A valid /spar depth as text, or None: a named depth, or a whole number from 1 (as a number or digits)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return str(value) if 1 <= value < 10 ** 6 else None
    if isinstance(value, str):
        if value in DEPTHS:
            return value
        if value in OLD_DEPTHS:
            return OLD_DEPTHS[value]
        if WHOLE.fullmatch(value):
            return value
    return None


def spar_depth(path: Path | None = None) -> tuple[str, str | None]:
    """The default /spar effort and, when the saved value isn't valid, a notice saying so (then: normal). The old
    names standard and deep read as normal and thorough."""
    try:
        data = json.loads((path or settings_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return "normal", None
    spar = data.get("spar") if isinstance(data, dict) else None
    if not isinstance(spar, dict) or "default_depth" not in spar:
        return "normal", None
    depth = depth_value(spar["default_depth"])
    if depth is None:
        return "normal", (f"spar.default_depth {spar['default_depth']!r} is not a valid depth ({DEPTH_HELP}); "
                          "using normal")
    return depth, None


def project_never(root: Path) -> bool:
    """The project's DESIGN.md (root or docs/) says `css: never` outside code blocks. A DESIGN.md that exists but
    can't be read counts as `css: never`: an unknown project policy never lets the machine switch allow styling."""
    for candidate in (root / "DESIGN.md", root / "docs" / "DESIGN.md"):
        if not os.path.lexists(candidate):
            continue
        try:
            text = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return True
        kept, fence = [], ""
        for line in text.splitlines():
            found = FENCE.match(line)
            if fence:
                fence = "" if found and found.group(1)[0] == fence[0] else fence
                continue
            if found:
                fence = found.group(1)
                continue
            kept.append(re.sub(r"`[^`\n]*`", "", line))
        if NEVER.search("\n".join(kept)):
            return True
    return False


def css_allowed(root: Path | None = None, path: Path | None = None) -> bool:
    """Whether styling may be written now: the machine switch is on and the project doesn't say `css: never`."""
    return read(path)["css"] == "on" and not (root is not None and project_never(root))


def write(path: Path, data: dict) -> None:
    """Replace the file atomically, keeping keys this version doesn't know."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        existing = json.loads(path.read_text(encoding="utf-8"))
        existing = existing if isinstance(existing, dict) else {}
    except (OSError, ValueError, UnicodeError):
        existing = {}
    existing.update(data)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".settings-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(json.dumps(existing, indent=2) + "\n")
        os.replace(name, path)
        name = None
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


def set_tracking(path: Path, args: argparse.Namespace) -> int:
    """Save one `tracking` setting; refuse unusable text with nothing changed. Keys this version doesn't know stay."""
    part = dict(tracking_part(path))
    item = args.item
    if item in TRACK_SERVICES:
        if args.value == "off":
            part.pop(item, None)
        else:
            current = part.get(item)
            part[item] = {**(current if isinstance(current, dict) else {}), "mode": args.value}
        shown = f"{item} is now {args.value}"
    elif item == "parallel":
        part["parallel"] = args.value
        shown = f"parallel runs now use {args.value}"
    elif item == "map":
        keyword, project = tracking_text(args.keyword), tracking_text(args.project)
        if keyword is None or project is None:
            print("REFUSED: a keyword and a project are each one line of 1 to 100 characters", file=sys.stderr)
            return 2
        raw = part.get("map")
        part["map"] = {**(raw if isinstance(raw, dict) else {}), keyword: project}
        shown = f"folders with '{keyword}' now go to Clockify project '{project}'"
    elif item == "default":
        project = tracking_text(args.project)
        if project is None:
            print("REFUSED: a project is one line of 1 to 100 characters", file=sys.stderr)
            return 2
        part["default"] = project
        shown = f"other folders now go to Clockify project '{project}'"
    else:
        board = tracking_board(args.page_id)
        if board is None:
            print("REFUSED: a Salt page id is 1 to 128 letters, digits or . _ : -", file=sys.stderr)
            return 2
        part["board"] = board
        shown = f"the Salt Tasks board is now {board}"
    write(path, {"tracking": part})
    print(f"tracking: {shown} on this machine ({path})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", help="settings file (default ~/.workflow-axa/settings.json or WORKFLOW_AXA_SETTINGS)")
    sub = parser.add_subparsers(dest="command", required=True)
    show = sub.add_parser("show")
    show.add_argument("--root", type=Path)
    css = sub.add_parser("css")
    css.add_argument("value", choices=VALUES)
    sub.add_parser("init")
    spar = sub.add_parser("spar")
    spar.add_argument("setting", choices=("depth",))
    spar.add_argument("value")
    track = sub.add_parser("tracking").add_subparsers(dest="item", required=True)
    for service in TRACK_SERVICES:
        track.add_parser(service).add_argument("value", choices=(*TRACK_MODES, "off"))
    track.add_parser("parallel").add_argument("value", choices=TRACK_PARALLEL)
    mapping = track.add_parser("map")
    mapping.add_argument("keyword")
    mapping.add_argument("project")
    track.add_parser("default").add_argument("project")
    track.add_parser("board").add_argument("page_id")
    args = parser.parse_args(argv)
    path = settings_path(args.file)
    if args.command == "tracking":
        return set_tracking(path, args)
    if args.command == "show":
        depth, notice = spar_depth(path)
        out = {"file": str(path), "exists": path.is_file(), **read(path), "spar_default_depth": depth,
               "tracking": tracking(path)}
        if notice:
            out["spar_notice"] = notice
        if args.root:
            out["project_css_never"] = project_never(args.root)
            out["css_allowed_here"] = css_allowed(args.root, path)
        print(json.dumps(out, indent=2))
        return 0
    if args.command == "init":
        if path.exists():
            print(f"KEPT: {path} exists; nothing changed")
            return 0
        write(path, DEFAULT)
        print(f"CREATED: {path} with css off")
        return 0
    if args.command == "spar":
        depth = depth_value(args.value)
        if depth is None:
            print(f"REFUSED: {args.value!r} is not a /spar depth; use {DEPTH_HELP}", file=sys.stderr)
            return 2
        try:
            current = json.loads(path.read_text(encoding="utf-8")).get("spar")
        except (OSError, ValueError, UnicodeError, AttributeError):
            current = None
        write(path, {"spar": {**(current if isinstance(current, dict) else {}), "default_depth": depth}})
        print(f"/spar now defaults to depth {depth} on this machine ({path})")
        return 0
    write(path, {"css": args.value})
    print(f"css is now {args.value} for every project on this machine ({path})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
