#!/usr/bin/env python3
"""Compare a project's `workflow-axa rules checked` line with the installed rules library.

usage: python -X utf8 -I rules_stamp.py <project-root>
Workflow startup: add --maintenance [--source relative.md ...] for JSON.
Only --maintenance --record {clear,keep,applied} KEY saves a local review receipt.

Prints one state and what to do. CURRENT: say nothing. BEHIND: tell the owner in one line which changes are
newer (printed from rules/CHANGES.md) and offer the rules audit; never block. NONE: run the normal readiness
check; after a passed audit, offer the printed line. AHEAD: the installed library is older than the project's
line, so the install needs updating. Always exits 0 except on bad usage, because the line is information only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import re
import sys
from pathlib import Path

RULES = Path(__file__).resolve().parents[1] / 'rules'
STAMP = re.compile(r'workflow-axa rules checked:\s*(\d+\.\d+\.\d+)\s*\((\d{4}-\d{2}-\d{2})\)', re.I)
HEADING = re.compile(r'^## (\d+\.\d+\.\d+)\b.*$', re.M)
FILES = ('AGENTS.md', 'CLAUDE.md')


def version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split('.'))


def project_stamp(root: Path) -> tuple[str, str, str] | None:
    """(version, date, file) of the first line found in the root rule files."""
    for name in FILES:
        path = root / name
        if path.is_file():
            found = STAMP.search(path.read_text(encoding='utf-8', errors='replace'))
            if found:
                return found[1], found[2], name
    return None


def changes_since(stamp: str) -> str:
    """The CHANGES.md sections newer than the stamp, as written."""
    text = (RULES / 'CHANGES.md').read_text(encoding='utf-8')
    heads = list(HEADING.finditer(text))
    parts = []
    for i, head in enumerate(heads):
        if version(head[1]) > version(stamp):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            parts.append(text[head.start():end].strip())
    return '\n\n'.join(parts)


CATEGORIES = {
    "browser": r"\b(?:e2e|end.to.end|playwright|cypress|browser tests?)\b",
    "integration": r"\b(?:integration|db tests?|database tests?)\b",
    "formal": r"\b(?:formal verification|formal checks?|model check\w*|tlc)\b|tla\+",
    "suite": r"\b(?:full|entire|whole|all) (?:test )?(?:suite|tests?)\b|\bnpm test\b",
}
NEGATIVE = re.compile(r"\b(?:never|skip|avoid|do not|must not|no need|not required|optional)\b", re.I)
BROAD = re.compile(r"\b(?:always|every|any|all|before (?:reporting|finishing)|must|mandatory|required|full|entire)\b", re.I)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def sources(root, extra):
    names = {name for name in FILES if (root / name).exists() or (root / name).is_symlink()}
    for folder in (".claude/skills", ".agents/skills", ".codex/skills", ".claude/rules"):
        base = root / folder
        if not base.exists() and not base.is_symlink():
            continue
        if base.resolve() != base or not base.is_dir():
            raise ValueError(f"Check linked or invalid source: {folder}")
        for item in base.iterdir():
            if item.is_symlink() or item.resolve() != item:
                raise ValueError(f"Check linked source: {folder}")
            file = item if folder.endswith("rules") else item / "SKILL.md"
            if file.suffix.lower() == ".md" and (file.is_symlink() or file.is_file()):
                names.add(file.relative_to(root).as_posix())
    for name in extra:
        if Path(name).anchor or ".." in Path(name).parts or Path(name).suffix.lower() != ".md":
            raise ValueError("Expected project-relative Markdown instructions")
        names.add(Path(name).as_posix())
    if len(names) > 160:
        raise ValueError("Review source scope manually")
    texts = {}
    for name in sorted(names):
        file = root / name
        if file.resolve() != file or not file.is_file() or file.stat().st_size > 512000:
            raise ValueError(f"Check source manually: {name}")
        texts[name] = file.read_text(encoding="utf-8-sig")
    return texts


def signals(texts, changed):
    hits, conflicts = [], []
    for category, pattern in CATEGORIES.items():
        yes, no = [], []
        for name, text in texts.items():
            for n, line in enumerate(text.splitlines(), 1):
                if line.lstrip().startswith(("#", "|")) or not re.search(pattern, line, re.I):
                    continue
                where = [name, n]
                if NEGATIVE.search(line):
                    no.append(where)
                elif BROAD.search(line) or (category == "formal" and re.search(r"(?i)use when|run |rerun |before ", line)):
                    yes.append(where)
                    if name in changed and not any(h[:2] == [category, name] for h in hits):
                        hits.append([category, *where])
        if yes and no and any(x[0] in changed for x in yes + no):
            conflicts.append([category, yes[0], no[0]])
    return hits, conflicts


def previous(path):
    try:
        data = json.loads(path.read_text(encoding="utf8"))
        if (isinstance(data, dict) and isinstance(data.get("files"), dict)
                and isinstance(data.get("version"), str) and re.fullmatch(r"\d+\.\d+\.\d+", data["version"])
                and data.get("outcome") in ("keep", "applied", "clear")
                and data.get("key") == digest({k: data.get(k) for k in ("files", "version", "scope", "schema")})):
            return data
    except (OSError, ValueError):
        pass
    return {}


def maintenance(args):
    root = args.root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected a project directory")
    texts = sources(root, args.source)
    installed = json.loads((RULES / "version.json").read_text(encoding="utf8"))["rules_version"]
    scope = digest([os.path.normcase(str(root)), sorted(set(args.source))])
    cache = Path.home() / ".workflow-axa/maintenance" / (scope + ".json")
    if cache.resolve() != cache or cache.is_relative_to(root):
        raise ValueError("Unsafe local maintenance cache")
    prior = previous(cache)
    files = {name: digest(text) for name, text in texts.items()}
    snapshot = dict(files=files, version=installed, scope=scope, schema=1)
    key = digest(snapshot)
    stamps = {m[1] for name in FILES for m in STAMP.finditer(texts.get(name, ""))}
    stamp = ("ahead" if any(version(v) > version(installed) for v in stamps) else
             "conflict" if len(stamps) > 1 else "none" if not stamps else
             "current" if installed in stamps else "behind")
    if prior.get("scope") != scope or prior.get("schema") != 1:
        prior = {}
    old = prior.get("files", {})
    changed = sorted(name for name in files.keys() | old.keys() if files.get(name) != old.get(name))
    base = prior.get("version") or (min(stamps, key=version) if stamps else installed)
    if stamp == "ahead" or version(base) > version(installed):
        state = "ahead"
    elif not texts:
        state = "empty"
    elif not changed and base == installed:
        state = "quiet"
    else:
        state = "review"
    if args.record:
        outcome, expected = args.record
        if outcome not in ("clear", "keep", "applied") or expected != key or state != "review":
            raise ValueError("Invalid decision or stale snapshot. Scan again.")
        cache.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=cache.parent, delete=False, encoding="utf8") as temp:
            json.dump(dict(snapshot, outcome=outcome, key=key), temp)
        os.replace(temp.name, cache)
        return dict(state="recorded")
    result = dict(state=state, stamp=stamp, installed=installed)
    if state == "review":
        updates = HEADING.findall(changes_since(base)) if version(base) < version(installed) else []
        hits, conflicts = signals(texts, set(files) if base != installed else set(changed))
        result.update(key=key, changed=changed, updates=updates, signals=hits[:20],
                      more=len(hits) > 20, conflicts=conflicts)
    return result


def main(argv: list[str]) -> int:
    if "--maintenance" in argv:
        parser = argparse.ArgumentParser()
        parser.add_argument("root", type=Path)
        parser.add_argument("--maintenance", action="store_true")
        parser.add_argument("--source", action="append", default=[])
        parser.add_argument("--record", nargs=2)
        args = parser.parse_args(argv[1:])
        try:
            print(json.dumps(maintenance(args)))
        except (ValueError, OSError, RuntimeError) as exc:
            print(json.dumps(dict(state="incomplete", reason=str(exc))))
            return 2
        return 0
    if len(argv) != 2 or not Path(argv[1]).is_dir():
        print(__doc__)
        return 2
    root = Path(argv[1]).resolve()
    installed = json.loads((RULES / 'version.json').read_text(encoding='utf-8'))['rules_version']
    line = f'workflow-axa rules checked: {installed} (YYYY-MM-DD)'
    stamp = project_stamp(root)
    if stamp is None:
        print(f'STATE: NONE (installed rules {installed})')
        print('No line in AGENTS.md or CLAUDE.md. Run the normal readiness check. After a passed setup or audit, '
              f'offer the owner this line for the root AGENTS.md, with today\'s date: {line}')
        return 0
    found, date, name = stamp
    if version(found) == version(installed):
        print(f'STATE: CURRENT {found} ({name}, checked {date})')
        print('Say nothing about versions; continue with the normal readiness check.')
    elif version(found) > version(installed):
        print(f'STATE: AHEAD project {found} ({name}) > installed {installed}')
        print('The installed rules library is older than the one this project was checked with. Tell the owner '
              'to update the install (rule-maker diagnose); keep using the project rules meanwhile.')
    else:
        newer = changes_since(found)
        versions = ', '.join(HEADING.findall(newer))
        print(f'STATE: BEHIND project {found} ({name}, checked {date}) < installed {installed}')
        print('Put the SAY sentence in your next reply to the owner, once. Never block the task on it; continue '
              'with the normal readiness check.')
        print(f'SAY: This project\'s rules were last checked against shared rules {found}. Newer changes: {versions}. '
              'Do you want the rules audit for just those changes? It does not hold up this task.\n')
        print(newer)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
