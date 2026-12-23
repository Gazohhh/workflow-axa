"""`tracker.py --report today|yesterday`: the hours per Clockify project for one local day and the titles of the Salt cards
that are In Progress. It reads only, works on a throwaway folder, and prints no key, address, entry id or description:
the morning brief and the end-of-day recap (skills/track/RECAP.md) are built from this text, so the Clockify key stays
out of the agent's commands."""
from __future__ import annotations

import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Mapping

from . import config as settings
from .clockify import Budget, Clockify, ClockifyError, parse
from .config import Config
from .salt import Salt, SaltError, shown
from .state import Store

DAYS = ("today", "yesterday")
USAGE = "Usage: tracker.py --report today|yesterday (today or yesterday, by this machine's clock)."


def day_window(day: str, now: datetime) -> tuple[datetime, datetime]:
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start = midnight - timedelta(days=1) if day == "yesterday" else midnight
    return start, start + timedelta(days=1)


def hours(entries: list[dict], names: Mapping[str, str], window: tuple[datetime, datetime], now: datetime) -> dict[str, timedelta]:
    """Time per project name inside the window; an entry still running counts up to now, and an entry that crosses the
    window's edge counts only the part inside it."""
    first, last = window
    out: dict[str, timedelta] = {}
    for item in entries:
        interval = item.get("timeInterval") or {}
        try:
            begin = parse(interval["start"]).astimezone(now.tzinfo)
            end = parse(interval["end"]).astimezone(now.tzinfo) if interval.get("end") else now
        except (KeyError, ValueError):
            continue
        span = min(end, last) - max(begin, first)
        if span <= timedelta(0):
            continue
        key = names.get(str(item.get("projectId") or ""), "(no project)" if not item.get("projectId") else "(other project)")
        out[shown(key)] = out.get(shown(key), timedelta()) + span
    return out


def report(config: Config, clockify: Clockify | None, salt: Salt | None, day: str, now: datetime) -> tuple[list[str], int]:
    lines: list[str] = []
    code = 0
    if config.clockify == "off" and config.salt == "off":
        return ["Nothing is connected."], 0
    window = day_window(day, now)
    if config.clockify != "off":
        if clockify is None:
            lines.append("Clockify is connected but CLOCKIFY_API_KEY is not set.")
            code = 1
        else:
            try:
                found = clockify.entries_between(window[0] - timedelta(days=1), window[1])
                total = hours(found, clockify.project_map(), window, now)
                lines.append(f"Clockify hours for {window[0].date().isoformat()} ({day}):")
                if total:
                    lines += [f"  {name}  {hm(span)}" for name, span in sorted(total.items())]
                    lines.append(f"  Total  {hm(sum(total.values(), timedelta()))}")
                else:
                    lines.append("  No Clockify time was recorded.")
            except ClockifyError as exc:
                lines.append(f"Clockify did not answer ({shown(exc)}).")
                code = 1
    if config.salt != "off":
        if not config.board:
            lines.append("No Salt board is set.")
        elif salt is None:
            lines.append("Salt is connected but WORKFLOW_AXA_SALT_URL or WORKFLOW_AXA_SALT_TOKEN is not set.")
            code = 1
        else:
            try:
                titles = salt.in_progress_titles(config.board)
                lines.append("In Progress in Salt:" if titles else "Nothing is In Progress in Salt.")
                lines += [f"- {title}" for title in titles]
            except (SaltError, KeyError, TypeError) as exc:
                lines.append(f"Salt did not answer ({shown(exc) if isinstance(exc, SaltError) else 'unexpected answer'}).")
                code = 1
    return lines, code


def hm(span: timedelta) -> str:
    total = int(span.total_seconds() // 60)
    return f"{total // 60} h {total % 60:02d} min"


def main(argv: list[str], env: Mapping[str, str] | None = None) -> int:
    if len(argv) != 2 or argv[0] != "--report" or argv[1] not in DAYS:
        print(USAGE)
        return 2
    config = settings.load(env)
    with tempfile.TemporaryDirectory() as scratch:
        store, budget = Store(Path(scratch)), Budget(total=30.0)
        clockify = Clockify(config.key, config.clockify_url, store, budget) \
            if config.clockify != "off" and config.key else None
        salt = Salt(config.salt_url, config.salt_token, store, budget) \
            if config.salt != "off" and config.salt_url and config.salt_token else None
        lines, code = report(config, clockify, salt, argv[1], datetime.now().astimezone())
    print("\n".join(lines))
    return code
