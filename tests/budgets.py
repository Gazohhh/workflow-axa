"""Read the word budgets in budgets.json (one file, one reason per budget) and check a text against one."""
from __future__ import annotations

import json
from pathlib import Path

BUDGETS = json.loads((Path(__file__).with_name("budgets.json")).read_text(encoding="utf-8"))["budgets"]


def limit(name: str) -> int:
    return BUDGETS[name]["limit"]


def assert_within(case, name: str, words: int, msg: object = None) -> None:
    """Fail `case` when `words` breaks budget `name` ("at most": <=, "below": <)."""
    entry = BUDGETS[name]
    detail = f"{name}: {words} words, budget {entry['rule']} {entry['limit']} ({entry['measures']})"
    if msg is not None:
        detail += f": {msg}"
    if entry["rule"] == "at most":
        case.assertLessEqual(words, entry["limit"], detail)
    elif entry["rule"] == "below":
        case.assertLess(words, entry["limit"], detail)
    else:
        raise ValueError(f"budgets.json: {name} has an unknown rule {entry['rule']!r}")
