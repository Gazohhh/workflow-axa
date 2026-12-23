"""`tracker.py --check`, `--projects` and `--find-board`: read-only help for the setup. They say what is connected and
what does not match, list the Clockify projects and list candidate Salt pages. They write nothing to Clockify or Salt and nothing to the tracker's state
folder (the clients work on a throwaway folder), and they never print a key, a token or an address: only whether each
is set."""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Mapping

from . import config as settings
from .clockify import Budget, Clockify, ClockifyError
from .config import Config
from .salt import Salt, SaltError, shown
from .state import Store


def report(config: Config, clockify: Clockify | None, salt: Salt | None) -> tuple[list[str], bool]:
    lines: list[str] = []
    problems = 0

    def problem(text: str) -> None:
        nonlocal problems
        problems += 1
        lines.append("  PROBLEM: " + text)

    if config.clockify == "off":
        lines.append("Clockify: off (not connected)")
    else:
        lines.append(f"Clockify: {config.clockify}")
        if not config.key:
            lines.append("  CLOCKIFY_API_KEY is not set")
            problems += 1
        else:
            lines.append("  CLOCKIFY_API_KEY is set")
            names: list[str] = []
            try:
                assert clockify is not None
                names = clockify.project_names()
                lines.append(f"  Clockify answered: {len(names)} project(s)")
            except (ClockifyError, AssertionError) as exc:
                problem(f"Clockify did not answer ({shown(exc)})")
            known = {n.lower() for n in names}
            if names:
                for keyword, project in config.folder_map.items():
                    state = "ok" if project.lower() in known else "no such project in Clockify"
                    lines.append(f"  map {keyword} -> {project}: {state}")
                    problems += state != "ok"
                if config.default:
                    state = "ok" if config.default.lower() in known else "no such project in Clockify"
                    lines.append(f"  default {config.default}: {state}")
                    problems += state != "ok"
            if not config.folder_map and not config.default:
                problem("no project map and no default: a session would not be logged")
        lines.append(f"  parallel: {config.parallel}")
    if config.salt == "off":
        lines.append("Salt: off (not connected)")
    else:
        lines.append(f"Salt: {config.salt}")
        if config.salt_url:
            lines.append("  WORKFLOW_AXA_SALT_URL is set")
        else:
            lines.append("  WORKFLOW_AXA_SALT_URL is not set or is not an https address")
            problems += 1
        if config.salt_token:
            lines.append("  WORKFLOW_AXA_SALT_TOKEN is set")
        else:
            lines.append("  WORKFLOW_AXA_SALT_TOKEN is not set")
            problems += 1
        if config.board:
            lines.append("  board: set")
        else:
            lines.append("  board: not set (settings.py tracking board <page id>)")
            problems += 1
        if config.salt_url and config.salt_token and config.board and salt is not None:
            why = salt.board_problem(config.board)
            if why is None:
                lines.append("  Salt answered: the board has Status with In Progress and Done")
            else:
                problem(f"Salt board problem: {shown(why)}")
    lines.append("Check passed." if not problems else f"Check found {problems} problem(s).")
    return lines, not problems


def find_board(salt: Salt, query: str) -> list[str]:
    try:
        found = salt.find(query)
    except SaltError as exc:
        return [f"Salt did not answer ({shown(exc)})."]
    if not found:
        return [f"Salt has no page that matches '{shown(query)}'."]
    return [f"{shown(page)}  {shown(title)}" for page, title in found]


def main(argv: list[str], env: Mapping[str, str] | None = None) -> int:
    config = settings.load(env)
    with tempfile.TemporaryDirectory() as scratch:
        store, budget = Store(Path(scratch)), Budget(total=30.0)
        clockify = Clockify(config.key, config.clockify_url, store, budget) \
            if config.clockify != "off" and config.key else None
        salt = Salt(config.salt_url, config.salt_token, store, budget) \
            if config.salt != "off" and config.salt_url and config.salt_token else None
        if argv[:1] == ["--projects"]:
            if clockify is None:
                print("Needs Clockify connected (mode and CLOCKIFY_API_KEY).")
                return 1
            try:
                names = clockify.project_names()
            except ClockifyError as exc:
                print(f"Clockify did not answer ({shown(exc)}).")
                return 1
            print("\n".join(shown(n) for n in names) if names else "Clockify has no projects.")
            return 0
        if argv[:1] == ["--find-board"]:
            query = " ".join(argv[1:]).strip()
            if salt is None or not query:
                print("Needs Salt connected (mode, WORKFLOW_AXA_SALT_URL and WORKFLOW_AXA_SALT_TOKEN) and search words.")
                return 1
            print("\n".join(find_board(salt, query)))
            return 0
        lines, ok = report(config, clockify, salt)
        print("\n".join(lines))
        return 0 if ok else 1

