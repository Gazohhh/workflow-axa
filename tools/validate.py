#!/usr/bin/env python3
"""Validate this package's structure and links; not host behavior or full YAML schemas."""

from __future__ import annotations

import argparse
import functools
import hashlib
import importlib.util
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
IGNORED = {".git", "__pycache__", ".artifacts", ".local-fixtures"}
# Files this validator itself reads. Which skills, hooks, assets and tests must exist is asserted independently by
# tests/test_package_contract.py, so a deleted file can't validate itself away (REDESIGN.md §11, G2/G5).
BASE_FILES = (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", "README.md", "CHANGELOG.md",
              "UPGRADE.md", "VALIDATION.md", "VENDORED-SKILLS.md", "CONTEXT.md", "skills/rule-maker/rules/version.json")
# One default ceiling per kind of file, advisory: a file above it is printed as a NOTE, never a failure (G5).
SKILL_CEILING = 2200
REFERENCE_CEILING = 3300


SKILL_ENTRY = re.compile(r"\./skills/([a-z0-9][a-z0-9-]*)")


def skill_entries(root: Path) -> list:
    try:
        entries = json.loads((root / ".claude-plugin/plugin.json").read_text(encoding="utf-8")).get("skills")
    except (OSError, ValueError, AttributeError):
        return []
    return entries if isinstance(entries, list) else []


def manifest_entry_errors(root: Path) -> list[str]:
    """plugin.json `skills` must be a non-empty list of unique `./skills/<name>` strings. Checked before any entry is
    used as a path, so a malformed entry (absolute, `..`, not a string) is never read."""
    entries = skill_entries(root)
    bad = [entry for entry in entries if not isinstance(entry, str) or not SKILL_ENTRY.fullmatch(entry)]
    errors = [f"plugin.json skill entry {json.dumps(entry)} is not ./skills/<name>." for entry in bad]
    if not entries:
        errors.append("plugin.json must register its skills as a non-empty list.")
    duplicates = sorted({e for e in entries if isinstance(e, str) and entries.count(e) > 1})
    errors += [f"plugin.json registers {entry} more than once." for entry in duplicates]
    return errors


def registered_names(root: Path) -> tuple[str, ...]:
    """The skills plugin.json registers, in its order; only well-formed `./skills/<name>` entries."""
    return tuple(found[1] for entry in skill_entries(root)
                 if isinstance(entry, str) and (found := SKILL_ENTRY.fullmatch(entry)))


def credit_rows(root: Path) -> list[tuple[list[str], list[str]]]:
    """VENDORED-SKILLS.md's credits table: per row, the backticked skill names (first column) and the backticked
    licence paths (third column), where `<name>` stands for each name of the row."""
    rows = []
    for line in (root / "VENDORED-SKILLS.md").read_text(encoding="utf-8").splitlines():
        cells = line.strip().strip("|").split("|")
        if line.startswith("|") and len(cells) >= 3 and not set(cells[0].strip()) <= {"-", " "}:
            names = re.findall(r"`([a-z0-9][a-z0-9-]*)`", cells[0])
            paths = [p for p in re.findall(r"`([^`]+)`", cells[2]) if p.endswith("LICENSE")]
            if names:
                rows.append((names, paths))
    return rows


def licensed_skills(root: Path) -> list[str]:
    """The formerly copied skills, from the credits table."""
    return sorted({name for names, _ in credit_rows(root) for name in names})


def licence_files(root: Path) -> list[str]:
    """Every licence file the credits table names: the licence requires the notice to travel with the text."""
    return sorted({p.replace("<name>", name) if "<name>" in p else p
                   for names, paths in credit_rows(root) for name in names for p in paths})


SYNONYMS_FAIL = False  # G4: a rejected CONTEXT.md synonym in skill prose is an advisory NOTE.
REPEAT_WORDS = 25


_UNITS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
NUMBER_WORDS = {word: i + 1 for i, word in enumerate(_UNITS)}
NUMBER_WORDS.update({w: i + 10 for i, w in enumerate(("ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
                                                      "sixteen", "seventeen", "eighteen", "nineteen"))})
for _tens, _base in (("twenty", 20), ("thirty", 30)):
    NUMBER_WORDS[_tens] = _base
    NUMBER_WORDS.update({f"{_tens}-{unit}": _base + i + 1 for i, unit in enumerate(_UNITS)})
_COUNT = "(\\d+|" + "|".join(sorted(NUMBER_WORDS, key=len, reverse=True)) + ")"
# A total: "21 skills", "twenty-one registered skills", "all twenty complete skill folders".
TOTAL_RE = re.compile(rf"\b{_COUNT}\s+(?:(?:registered|complete|installable|local|bundled|separate)\s+)*"
                      r"(?:skills|skill folders)\b", re.I)  # a bare "N folders" is not a skill count
VENDORED_RE = re.compile(rf"\b{_COUNT}\s+vendored\b", re.I)
_VERSION = r"(\d+\.\d+\.\d+(?:-[0-9A-Za-z.]*[0-9A-Za-z])?)"
PACKAGE_RE = re.compile(r"\bworkflow[ -]axa\s*(?:—|–|-|:)?\s*v?" + _VERSION, re.I)
RULES_RE = re.compile(r"\b(?:rules|library)\b(?:\s+library)?\s*\(?\s*" + _VERSION, re.I)
SECTION_VERSION_RE = re.compile(r"\b(?:\d+\.\d+\.\d+(?:-rc\.\d+)?|rc\.\d+)\b")


def _current_sections(text: str, version: str) -> str:
    """Drop `##` sections whose heading names only an older release; they are history."""
    kept = []
    for part in re.split(r"(?m)^(?=## )", text):
        heading = part.split("\n", 1)[0]
        if heading.startswith("## ") and SECTION_VERSION_RE.search(heading) and version not in heading:
            continue
        kept.append(part)
    return "".join(kept)


def doc_fact_errors(root: Path, version: str, rules_version: str, skills: int, vendored: int) -> list[str]:
    """Hand-kept counts and versions in the user-facing docs must match the manifests."""
    errors: list[str] = []
    validation = (root / "VALIDATION.md").read_text(encoding="utf-8")
    current = re.search(r"\A# [^\n]*\n\n(## Current verification\n.*?)(?=\n## History)", validation, re.S)
    if not current:
        errors.append("VALIDATION.md must open with '## Current verification' followed by a '## History' heading.")
    scoped = {
        "README.md": (root / "README.md").read_text(encoding="utf-8"),
        "CHANGELOG.md": _current_sections((root / "CHANGELOG.md").read_text(encoding="utf-8"), version),
        "UPGRADE.md": _current_sections((root / "UPGRADE.md").read_text(encoding="utf-8"), version),
        "VENDORED-SKILLS.md": (root / "VENDORED-SKILLS.md").read_text(encoding="utf-8"),
        "VALIDATION.md": current[1] if current else "",
    }
    for name, text in scoped.items():
        text = re.sub(r"^```.*?^```[^\n]*$", "", text, flags=re.M | re.S)
        expected = vendored if name == "VENDORED-SKILLS.md" else skills
        for match in TOTAL_RE.finditer(text):
            count = int(match[1]) if match[1].isdigit() else NUMBER_WORDS[match[1].lower()]
            if count != expected:
                errors.append(f"{name} states {count} skills ('{match[0]}'); the package has {expected}.")
        for match in VENDORED_RE.finditer(text):
            count = int(match[1]) if match[1].isdigit() else NUMBER_WORDS[match[1].lower()]
            if count != vendored:
                errors.append(f"{name} states {count} vendored skills ('{match[0]}'); the package has {vendored}.")
        for match in PACKAGE_RE.finditer(text):
            if match[1] != version:
                errors.append(f"{name} states package {match[1]} ('{match[0]}'); plugin.json says {version}.")
        for match in RULES_RE.finditer(text):
            if match[1] != rules_version:
                errors.append(f"{name} states rules {match[1]} ('{match[0]}'); version.json says {rules_version}.")
    return errors


@functools.cache
def _docs_check():
    """skills/rule-maker/scripts/docs_check.py, loaded by path: its repeated-paragraph function is reused here."""
    name = "workflow_axa_docs_check"
    spec = importlib.util.spec_from_file_location(name, ROOT / "skills/rule-maker/scripts/docs_check.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses look their module up while the file runs
    spec.loader.exec_module(module)
    return module


def _skill_markdown(root: Path) -> list[tuple[str, Path]]:
    """(path below skills/, file) of each .md under skills/."""
    found = []
    for path in sorted((root / "skills").rglob("*.md")):
        if any(part in IGNORED for part in path.relative_to(root).parts):
            continue
        found.append((path.relative_to(root / "skills").as_posix(), path))
    return found


def reference_files(root: Path) -> dict[str, int]:
    """Word count of each reference file: a skill .md that is not SKILL.md."""
    return {relative: len(path.read_text(encoding="utf-8").split())
            for relative, path in _skill_markdown(root) if path.name != "SKILL.md"}


FLOWS = "skills/workflow/flows"
FLOW_KEYS = ("name", "uses", "fallbacks", "approval-exceptions")


def flow_index_errors(root: Path, registered: tuple[str, ...]) -> list[str]:
    """C-FLOW-1: every INDEX.md row names an existing recipe and every recipe has a row (INDEX.md and TEMPLATE.md
    excluded); each recipe's frontmatter has exactly name (its file name), uses (registered skills), fallbacks and
    approval-exceptions, and never routing signals, which live only in the index."""
    folder = root / FLOWS
    if not folder.is_dir():
        return []
    index = folder / "INDEX.md"
    if not index.is_file():
        return [f"{FLOWS}/INDEX.md is missing; the router reads only the index."]
    errors = []
    rows = {}
    for line in index.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")] if line.startswith("|") else []
        link = re.fullmatch(r"\[([\w.-]+\.md)\]\(([\w.-]+\.md)\)", cells[-1]) if len(cells) == 3 else None
        if link:
            if cells[0] in rows or link[2] in rows.values():
                errors.append(f"{FLOWS}/INDEX.md lists '{cells[0]}' ({link[2]}) more than once.")
            rows[cells[0]] = link[2]
            if link[1] != link[2] or Path(link[2]).stem != cells[0]:
                errors.append(f"{FLOWS}/INDEX.md: row '{cells[0]}' must link its own file {cells[0]}.md.")
    files = sorted(p.name for p in folder.glob("*.md") if p.name not in ("INDEX.md", "TEMPLATE.md"))
    for name, file in rows.items():
        if not (folder / file).is_file():
            errors.append(f"{FLOWS}/INDEX.md lists {file}, which does not exist.")
    for file in files:
        if file not in rows.values():
            errors.append(f"{FLOWS}/{file} has no row in INDEX.md.")
            continue
        text = (folder / file).read_text(encoding="utf-8")
        found = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
        fields = dict(re.findall(r"^([\w-]+):\s*(.*)$", found[1], re.M)) if found else {}
        if sorted(fields) != sorted(FLOW_KEYS):
            errors.append(f"{FLOWS}/{file}: frontmatter must have exactly {', '.join(FLOW_KEYS)} (signals belong in "
                          f"INDEX.md); it has {', '.join(sorted(fields)) or 'none'}.")
            continue
        if fields["name"] != Path(file).stem:
            errors.append(f"{FLOWS}/{file}: name must be {Path(file).stem}.")
        uses = re.fullmatch(r"\[([^\]]*)\]", fields["uses"].strip())
        for skill in [s.strip() for s in uses[1].split(",") if s.strip()] if uses else [None]:
            if skill not in registered:
                errors.append(f"{FLOWS}/{file}: uses names {skill!r}, which is not a registered skill.")
        fallbacks = re.fullmatch(r"\[([^\]]+)\]", fields["fallbacks"].strip())
        if not fallbacks or not fields["approval-exceptions"].strip():
            errors.append(f"{FLOWS}/{file}: fallbacks must list at least one name and approval-exceptions must be set.")
    return errors


def ceiling_notes(root: Path) -> list[str]:
    """Advisory: SKILL.md files above SKILL_CEILING words and reference files above REFERENCE_CEILING words."""
    notes = []
    for relative, path in _skill_markdown(root):
        words = len(path.read_text(encoding="utf-8").split())
        ceiling = SKILL_CEILING if path.name == "SKILL.md" else REFERENCE_CEILING
        if words > ceiling:
            notes.append(f"skills/{relative}: {words} words, above the {ceiling}-word default ceiling")
    return notes


def repeat_notes(root: Path) -> list[str]:
    """Paragraphs of REPEAT_WORDS or more words that appear in two or more skill .md files. Each one fails validation."""
    files = dict((path, relative) for relative, path in _skill_markdown(root))
    notes = []
    for repeat in _docs_check().repeated_paragraphs(list(files), REPEAT_WORDS):
        places = ", ".join(f"skills/{files[path]}:{line}" for path, line in repeat.places)
        words = repeat.text.split()
        notes.append(f"repeated paragraph ({len(words)} words) in {places}: \"{' '.join(words[:8])} ...\"")
    return notes


@dataclass(frozen=True)
class Vocabulary:
    terms: list[str]  # case-folded
    avoid: dict[str, str]  # case-folded rejected synonym -> its term
    identifiers: list[str]  # exact forms a hook, script, test or record depends on
    owners: list[tuple[str, str]]  # (rule, owner file)
    owner_rows: list[tuple[str, str, str]]  # (rule, owner file, key phrase or "")


def read_vocabulary(root: Path) -> Vocabulary:
    """Parse CONTEXT.md: `**Term**:` lines with an `_Avoid_: a, b` line under `## Language`, the backticked list
    items under `## Identifiers that keep their form`, and the table under `## Rule owners`: rule, backticked owner
    file and an optional double-quoted key phrase."""
    terms, avoid, identifiers, owners, owner_rows = [], {}, [], [], []
    section = ""
    for number, line in enumerate((root / "CONTEXT.md").read_text(encoding="utf-8").splitlines(), 1):
        if line.startswith("## "):
            section = line[3:].strip()
        elif section == "Language" and (term := re.fullmatch(r"\*\*(.+?)\*\*:\s*", line)):
            terms.append(term[1].casefold())
        elif section == "Language" and (rejected := re.fullmatch(r"_Avoid_:\s*(.+)", line)):
            if not terms:
                raise ValueError(f"CONTEXT.md:{number}: an _Avoid_ line needs a **Term**: line above it")
            for word in rejected[1].split(","):
                if word.strip():
                    avoid[word.strip().casefold()] = terms[-1]
        elif section == "Identifiers that keep their form" and (item := re.match(r"- `([^`]+)`", line)):
            identifiers.append(item[1])
        elif section == "Rule owners" and line.startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) in (2, 3) and re.fullmatch(r"`[^`]+`", cells[1]):
                owners.append((cells[0], cells[1].strip("`")))
                phrase = cells[2] if len(cells) == 3 else ""
                if phrase and not re.fullmatch(r'"[^"]+"', phrase):
                    raise ValueError(f"CONTEXT.md:{number}: a key phrase is one double-quoted phrase, not {phrase}")
                owner_rows.append((cells[0], cells[1].strip("`"), phrase.strip('"')))
    return Vocabulary(terms, avoid, identifiers, owners, owner_rows)


def vocabulary_errors(root: Path) -> list[str]:
    vocabulary, errors = read_vocabulary(root), []
    if not vocabulary.terms or not vocabulary.owners:
        errors.append("CONTEXT.md needs its ## Language terms and its ## Rule owners table.")
    for word in sorted(set(vocabulary.avoid) & {identifier.casefold() for identifier in vocabulary.identifiers}):
        errors.append(f"CONTEXT.md lists '{word}' both as a rejected synonym and as an identifier.")
    for rule, owner in vocabulary.owners:
        if not (root / owner).is_file():
            errors.append(f"CONTEXT.md names a missing owner file for '{rule}': {owner}")
    return errors


def synonym_findings(root: Path) -> list[str]:
    """Each CONTEXT.md rejected synonym in skill .md prose: outside code, HTML comments and the identifiers that keep
    their form."""
    vocabulary, docs_check, findings = read_vocabulary(root), _docs_check(), []
    patterns = {word: re.compile(r"(?<![\w-])" + r"\s+".join(map(re.escape, word.split())) + r"(?![\w-])", re.I)
                for word in vocabulary.avoid}
    masked = [re.compile(re.escape(identifier), re.I) for identifier in vocabulary.identifiers
              if any(pattern.search(identifier) for pattern in patterns.values())]
    for relative, path in _skill_markdown(root):
        lines = docs_check.prose_lines(path.read_text(encoding="utf-8-sig"))
        for number, line in enumerate(lines, 1):
            for identifier in masked:
                line = identifier.sub(lambda found: " " * len(found[0]), line)
            for word, pattern in patterns.items():
                for _ in pattern.finditer(line):
                    findings.append(f"synonym '{word}' (use '{vocabulary.avoid[word]}') in skills/{relative}:{number}")
    return findings


def package_notes(root: Path) -> list[str]:
    """Advisory findings printed as NOTE lines; they never fail validation."""
    root = root.resolve()
    notes: list[str] = ceiling_notes(root)
    if not SYNONYMS_FAIL and (root / "CONTEXT.md").is_file():
        notes += synonym_findings(root)
    return notes


CODE_DOCS = ("docs/RULE-CONTRACTS.md", "docs/ARCHITECTURE.md")
LINE_ANCHOR = re.compile(r"`(?:[\w./-]*\.\w+)?:\d+(?:-\d+)?`|(?<![\w/.-])[\w./-]+\.py:\d+\b")
CODE_NAME = r"`(?:[A-Z]\w*\.)?[A-Za-z_]\w*(?:\(\))?`"  # a name or Class.method
CODE_REFERENCE = re.compile(r"`((?:[\w.-]+/)*[\w.-]+\.py)`((?:\s*(?:,|/|and)?\s*" + CODE_NAME + r")+)")
CALL_NAME = re.compile(r"`((?:[A-Z]\w*\.)?[A-Za-z_]\w*)\(\)`")
CODE_AREAS = ("hooks", "skills", "tools")


def _python_files(root: Path, areas=CODE_AREAS) -> list[Path]:
    return [path for area in areas if (root / area).is_dir() for path in sorted((root / area).rglob("*.py"))
            if not any(part in IGNORED for part in path.relative_to(root).parts)]


STRING_BLOCK = re.compile(r'("""|\'\'\')(?:.|\n)*?\1')


@functools.lru_cache(maxsize=None)
def _source(path: Path) -> str:
    """A Python file's text with its triple-quoted strings blanked (line numbers kept). The scans below read code
    lines with expressions instead of parsing every file: a full parse of hooks/, skills/ and tools/ costs about a
    second, and validate.py stays under five."""
    text = path.read_text(encoding="utf-8-sig")
    return STRING_BLOCK.sub(lambda block: "\n" * block[0].count("\n"), text)


TOP_DEF = re.compile(r"^(?:async\s+def|def|class)\s+([A-Za-z_]\w*)", re.M)
TOP_ASSIGN = re.compile(r"^([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*(?::[^=\n]+)?=(?!=)", re.M)


def _names(path: Path) -> set[str]:
    """Top-level def, class and assignment names of a Python file, plus `Class.method` for each class's functions."""
    text = _source(path)
    found = set(TOP_DEF.findall(text))
    found.update(name.strip() for names in TOP_ASSIGN.findall(text) for name in names.split(","))
    current = None
    for line in text.splitlines():
        if line[:1].strip() and not line.startswith(("#", "@", ")", "]", "}")):
            current = (re.match(r"class\s+([A-Za-z_]\w*)", line) or [None, None])[1]
        elif current and (method := re.match(r"    (?:async\s+)?def\s+([A-Za-z_]\w*)", line)):
            found.add(f"{current}.{method[1]}")
    return found


def code_reference_errors(root: Path, docs=CODE_DOCS) -> list[str]:
    """S2: the code a contract document cites resolves by name, never by line number. A backticked `path.py` followed
    by backticked names must define each name at the top level (or as `Class.method`); a backticked `name()` anywhere
    must be defined in some file under hooks/, skills/ or tools/; a `file:NNN` line anchor is an error."""
    errors: list[str] = []
    files = _python_files(root)
    by_name: dict[str, list[Path]] = {}
    for path in files:
        by_name.setdefault(path.name, []).append(path)
    everywhere = set().union(*(_names(path) for path in files))
    for doc in docs:
        if not (root / doc).is_file():
            continue
        text = (root / doc).read_text(encoding="utf-8-sig")
        for number, line in enumerate(text.splitlines(), 1):
            for anchor in LINE_ANCHOR.finditer(line):
                errors.append(f"{doc}:{number}: line anchor {anchor[0]}; cite the file and the function or constant "
                              "name instead, because line numbers drift.")
            for found in CODE_REFERENCE.finditer(line):
                cited = found[1]
                target = root / cited if "/" in cited else None
                if target is None:
                    matches = by_name.get(cited, [])
                    target = matches[0] if len(matches) == 1 else None
                    if len(matches) > 1:
                        errors.append(f"{doc}:{number}: `{cited}` names several files; give its path.")
                        continue
                if target is None or not target.is_file():
                    errors.append(f"{doc}:{number}: `{cited}` does not exist.")
                    continue
                defined = _names(target)
                for name in re.findall(r"`([^`]+)`", found[2]):
                    if name.removesuffix("()") not in defined:
                        errors.append(f"{doc}:{number}: `{cited}` defines no `{name}`.")
            for name in CALL_NAME.findall(line):
                if name not in everywhere:
                    errors.append(f"{doc}:{number}: `{name}()` is defined nowhere under hooks/, skills/ or tools/.")
    return errors


def _normal(text: str) -> str:
    return " ".join(re.sub(r"[*`]", "", text).casefold().split())


def owner_phrase_errors(root: Path) -> list[str]:
    """S3: an owner-table row's key phrase must be in its owner file, and in no other skill or rules .md file: a file
    that holds it restates the rule instead of pointing to the owner."""
    errors: list[str] = []
    rows = [(rule, owner, phrase) for rule, owner, phrase in read_vocabulary(root).owner_rows if phrase]
    if not rows:
        return errors
    texts = {relative: _normal(path.read_text(encoding="utf-8-sig")) for relative, path in _skill_markdown(root)}
    for rule, owner, phrase in rows:
        wanted = _normal(phrase)
        owner_text = _normal((root / owner).read_text(encoding="utf-8-sig")) if (root / owner).is_file() else ""
        if wanted not in owner_text:
            errors.append(f"CONTEXT.md: the owner file of '{rule}' ({owner}) lacks its key phrase \"{phrase}\".")
        for relative, text in texts.items():
            if f"skills/{relative}" != owner and wanted in text:
                errors.append(f"skills/{relative} restates '{rule}' (key phrase \"{phrase}\"); point to {owner} instead.")
    return errors


HISTORY = ("docs/plans/", "docs/archive/")


def _history_only_names(root: Path) -> set[str]:
    """File names that exist only under docs/plans/ or docs/archive/."""
    live, old = set(), set()
    for path in root.rglob("*.md"):
        relative = path.relative_to(root).as_posix()
        if any(part in IGNORED for part in path.relative_to(root).parts):
            continue
        (old if relative.startswith(HISTORY) else live).add(path.name)
    return old - live


def owner_location_errors(root: Path) -> list[str]:
    """S4: an owner names a current file, never a task record or the archive (AGENTS.md: those are never current
    rules). Checked: CONTEXT.md's owner column, and in docs/RULE-CONTRACTS.md every `- Owner` line and every table
    column whose heading says Owner or Contract."""
    errors: list[str] = []
    history_names = _history_only_names(root)

    def bad(cell: str) -> str | None:
        if any(marker in cell for marker in HISTORY):
            return "a docs/plans/ or docs/archive/ path"
        named = [name for name in re.findall(r"[\w.-]+\.md\b", cell) if name in history_names]
        return f"{named[0]}, which exists only under docs/plans/ or docs/archive/" if named else None

    for rule, owner, _ in read_vocabulary(root).owner_rows:
        if (why := bad(owner)):
            errors.append(f"CONTEXT.md: the owner of '{rule}' is {why}.")
    doc = root / "docs/RULE-CONTRACTS.md"
    if not doc.is_file():
        return errors
    columns: list[int] = []
    for number, line in enumerate(doc.read_text(encoding="utf-8-sig").splitlines(), 1):
        if re.match(r"\s*-\s*Owner\b", line) and (why := bad(line)):
            errors.append(f"docs/RULE-CONTRACTS.md:{number}: an Owner line names {why}.")
        if not line.startswith("|"):
            columns = []
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not columns and not set("".join(cells)) <= set("-: "):
            columns = [i for i, cell in enumerate(cells) if re.search(r"\b(?:owner|contract)\b", cell, re.I)]
            for i in columns:
                if (why := bad(cells[i])):
                    errors.append(f"docs/RULE-CONTRACTS.md:{number}: the '{cells[i]}' column heading names {why}.")
            columns = columns or [-1]
            continue
        for i in columns:
            if 0 <= i < len(cells) and (why := bad(cells[i])):
                errors.append(f"docs/RULE-CONTRACTS.md:{number}: an owner or contract cell names {why}.")
    return errors


PATH_REFERENCE = re.compile(r"`([^`\s]+\.(?:py|md|json|mjs|ts))`")
# S5 exclusions, each with its reason:
#  - a path holding a placeholder (`<task>`, `<name>`, `YYYY`, `*`) names a pattern, not a file;
#  - an absolute path, `~/...`, `$VAR/...` or a URL names something outside this repository;
#  - a bare file name without a folder (`PLAN.md`, `package.json`) is a generic name in the user's project;
#  - a path in a sentence that says it was removed, retired, renamed or archived is history, not a reference;
#  - `docs/plans/` and `.artifacts/` paths name task records and output of the user's project or of past tasks;
#  - a path under a project folder this package has no copy of (`src/`, `app/`, `tests/x.test.ts`-style examples
#    named in PATH_EXAMPLES) is an example of the user's project;
#  - files under a skill's `examples/` folder are sample records of a user's project, so their paths are not checked;
#  - PATH_EXCEPTIONS lists single (file, path) pairs that name a file in the user's project, each with its reason.
# A path right after a skill's name ("ui-design `scripts/class_rules.py`", "codebase-map's `examples/x.json`")
# resolves in that skill's folder.
PATH_PLACEHOLDER = re.compile(r"[<>*{}$]|YYYY|\.\.\.")
REMOVED_WORDS = re.compile(r"\b(?:removed|retired|renamed|archived|formerly|deleted|no longer ships?)\b", re.I)
PATH_EXCEPTIONS = {
    ("skills/verify-app/GUIDE.md", "features/README.md"): "the index of the per-app skill the guide writes into "
                                                          "the user's project (`.claude/skills/verify-<app>/`)",
}
PATH_EXAMPLES = ("src/", "app/", "lib/", "packages/", "node_modules/", "vendor/", "docs/plans/", ".artifacts/",
                 ".claude/", ".codex/", ".agents/", "tests/x.", "e2e/")


def _path_scope(root: Path) -> list[Path]:
    found = [root / name for name in ("AGENTS.md", "CONTEXT.md") if (root / name).is_file()]
    found += sorted((root / "docs").glob("*.md")) if (root / "docs").is_dir() else []
    return found + [path for _, path in _skill_markdown(root)]


def path_reference_errors(root: Path, files: list[Path] | None = None) -> list[str]:
    """S5: each backticked repository path to a .py, .md, .json, .mjs or .ts file exists, relative to the repository
    root, the file's folder, its skill folder or skills/. Exclusions: PATH_REFERENCE's comment above."""
    errors: list[str] = []
    skills = {p.name for p in (root / "skills").iterdir() if p.is_dir()} if (root / "skills").is_dir() else set()
    for path in files if files is not None else _path_scope(root):
        relative = path.relative_to(root).as_posix()
        if re.match(r"skills/[^/]+/examples/", relative):
            continue
        skill = root / "/".join(relative.split("/")[:2]) if relative.startswith("skills/") else None
        bases = [root, path.parent] + ([skill] if skill else []) + [root / "skills"]
        text = re.sub(r"^```.*?^```[^\n]*$", lambda block: "\n" * block[0].count("\n"),
                      path.read_text(encoding="utf-8-sig"), flags=re.M | re.S)  # code blocks out, line numbers kept
        for number, line in enumerate(text.splitlines(), 1):
            for found in PATH_REFERENCE.finditer(line):
                cited = found[1].rstrip(".,;:")
                if ("/" not in cited or PATH_PLACEHOLDER.search(cited) or cited.startswith(("/", "~", "http"))
                        or re.match(r"[A-Za-z]:", cited) or cited.startswith(PATH_EXAMPLES)):
                    continue
                start = max(line.rfind(". ", 0, found.start()), 0)
                end = line.find(". ", found.end())
                if REMOVED_WORDS.search(line[start:end if end >= 0 else len(line)]):
                    continue
                named = re.search(r"([a-z][a-z0-9-]*)(?:'s)?\s+$", line[:found.start()])
                extra = [root / "skills" / named[1]] if named and named[1] in skills else []
                if (relative, cited) not in PATH_EXCEPTIONS and not any((b / cited).exists() for b in bases + extra):
                    errors.append(f"{relative}:{number}: `{cited}` does not exist.")
    return errors


ARCHIVE_BANNER = "ARCHIVED — not a current rule"


def archive_errors(root: Path) -> list[str]:
    """A4: an archived SKILL.md cannot be loaded as a live skill and says so on its first line after the frontmatter;
    the archived test prompt says so on its first line."""
    errors: list[str] = []
    for path in sorted((root / "docs/archive").rglob("SKILL.md")) if (root / "docs/archive").is_dir() else []:
        relative = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        header = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
        if not header or not re.search(r"^disable-model-invocation: true$", header[1], re.M):
            errors.append(f"{relative}: archived skill needs `disable-model-invocation: true` in its frontmatter.")
        body = text[header.end():] if header else text
        if not body.lstrip("\n").startswith(ARCHIVE_BANNER):
            errors.append(f"{relative}: the first line after the frontmatter must start \"{ARCHIVE_BANNER}\".")
    prompt = root / "docs/archive/CLAUDE-TEST-PROMPT.txt"
    if prompt.is_file() and not prompt.read_text(encoding="utf-8-sig").startswith(ARCHIVE_BANNER):
        errors.append(f"docs/archive/CLAUDE-TEST-PROMPT.txt: the first line must start \"{ARCHIVE_BANNER}\".")
    return errors


# S6: file loads that cross a folder boundary, by (file, enclosing function). A load of a sibling file through
# `Path(__file__).with_name(...)` needs no entry; tools/ may load package scripts freely. An entry that no longer
# matches a load is an error too, so the list stays true.
CROSS_LOADS = {
    ("hooks/approval.py", "_load"): "the offer hook runs the workflow's own offers.py, settings.py and "
                                    "legacy_inventory.py, so hook and record scripts read one offer format",
    ("hooks/tracker_lib/config.py", "settings_module"): "the tracker reads the machine's tracking settings through "
                                                        "settings.py, the one reader of that file, so hook and "
                                                        "owner commands never disagree on a value",
    ("hooks/lib/checks.py", "reply_module"): "the hooks' library loads read_evidence.py from hooks/, the folder above "
                                             "it, once per process (the read-evidence library of the read checks)",
    ("hooks/lib/checks.py", "required_reads_module"): "rule-maker's required_reads.py is the one parser of the "
                                                      "required-read grammar (G3), shared with docs_check.py",
    ("hooks/lib/checks.py", "ui_cues"): "the style note uses ui-design's review_ui_diff.py cues, so the hook and the "
                                        "review list one set of cues",
    ("skills/codebase-map/scripts/kit_bindings.py", "kit_api"): "kit references resolve through the sibling "
                                                               "ui-design skill's check_design_kit.py",
    ("skills/rule-maker/scripts/activate_rules.py", "load_file_helpers"): "activation reuses the workflow's "
                                                                          "global_policy.py safe config writers",
    ("skills/workflow/scripts/offers.py", "agreement_missing"): "`offer create` reads the Agreement line with the "
                                                               "hook's own parser (phase_gate.py), so the two never "
                                                               "disagree on what counts as agreed",
    ("skills/workflow/scripts/record.py", "review_notes"): "review notes read workflow-deliver's completion_check.py "
                                                           "snapshot format",
    ("skills/workflow-deliver/scripts/completion_check.py", "_load_task_lock"): "the completion record and the "
                                                                                "task records share workflow's one "
                                                                                "task_lock.py lock",
}
LOADERS = ("spec_from_file_location", "run_path", "SourceFileLoader", "SourcelessFileLoader")


def _stdlib() -> frozenset[str]:
    return frozenset(getattr(sys, "stdlib_module_names", ())) | {"__future__"}


IMPORT_LINE = re.compile(r"^\s*import\s+([\w., ]+)|^\s*from\s+(\.*)([\w.]*)\s+import\b")
LOADER_CALL = re.compile(r"\b(?:" + "|".join(LOADERS) + r")\s*\(")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _snippet(lines: list[str], start: int, end: int):
    """The parsed statements of lines[start:end], dedented; None when they don't parse."""
    import ast
    import textwrap
    try:
        return ast.parse(textwrap.dedent("\n".join(lines[start:end])))
    except SyntaxError:
        return None


def _load_target(lines: list[str], number: int):
    """(enclosing function name or '<module>', the path expression of the loader call on line `number` (0-based) with
    names followed to their assignment in the function, then at the top level)."""
    import ast
    here = _indent(lines[number])
    start, owner = None, "<module>"
    for i in range(number - 1, -1, -1):
        found = re.match(r"(\s*)(?:async\s+)?def\s+([A-Za-z_]\w*)", lines[i])
        if found and len(found[1]) < here:
            start, owner = i, found[2]
            break
    if start is not None:
        end = next((i for i in range(start + 1, len(lines))
                    if lines[i].strip() and _indent(lines[i]) <= _indent(lines[start])), len(lines))
        tree = _snippet(lines, start, end)
    else:
        tree = next((t for size in range(1, 12) if (t := _snippet(lines, number, number + size))), None)
    if tree is None:
        return owner, None
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and
             (getattr(n.func, "attr", None) or getattr(n.func, "id", None)) in LOADERS]
    line = number - (start or number) + 1
    call = min(calls, key=lambda n: abs(n.lineno - line), default=None)
    target = call.args[-1] if call is not None and call.args else None
    local = {name.id: n.value for n in ast.walk(tree) if isinstance(n, ast.Assign)
             for name in n.targets if isinstance(name, ast.Name)}
    for _ in range(3):  # follow a name to its assignment in the function, then at the top level
        if not isinstance(target, ast.Name):
            break
        if target.id in local:
            target = local[target.id]
            continue
        top = next((i for i, text in enumerate(lines) if re.match(re.escape(target.id) + r"\s*=(?!=)", text)), None)
        parsed = next((t for size in range(1, 6) if top is not None and (t := _snippet(lines, top, top + size))), None)
        target = parsed.body[0].value if parsed and isinstance(parsed.body[0], ast.Assign) else None
    return owner, target


def import_boundary_errors(root: Path, allowed: dict | None = None) -> list[str]:
    """S6: hooks/*.py import only the standard library, hooks/ siblings and hooks/lib; skills/ scripts never import
    tools/ or tests/; tools/ never imports tests/; no file under hooks/, skills/ or tools/ loads a file from tests/; a
    load that crosses a folder boundary from hooks/ or skills/ is listed in CROSS_LOADS."""
    import ast
    allowed = CROSS_LOADS if allowed is None else allowed
    errors: list[str] = []
    stdlib = _stdlib()
    siblings = {p.stem for p in (root / "hooks").glob("*.py")} | {"lib", "tracker_lib"}
    seen: set[tuple[str, str]] = set()
    for path in _python_files(root):
        relative = path.relative_to(root).as_posix()
        area = relative.split("/", 1)[0]
        lines = _source(path).splitlines()
        for number, line in enumerate(lines, 1):
            found = IMPORT_LINE.match(line)
            if found and not found[2]:
                modules = [part.split(" as ")[0].strip() for part in found[1].split(",")] if found[1] else [found[3]]
                for module in filter(None, modules):
                    top = module.split(".", 1)[0]
                    if area == "hooks" and top not in stdlib and top not in siblings:
                        errors.append(f"{relative}:{number}: hooks import only the standard library and hooks/ "
                                      f"siblings, not '{module}'.")
                    if top == "tests" or (area == "skills" and top == "tools"):
                        errors.append(f"{relative}:{number}: {area}/ must not import '{module}'.")
            if not LOADER_CALL.search(line.split("#", 1)[0]) or re.match(r"\s*(?:def|class)\b", line):
                continue
            owner, target = _load_target(lines, number - 1)
            words = [n.value for n in ast.walk(target) if isinstance(n, ast.Constant) and isinstance(n.value, str)] \
                if target is not None else []
            if any(re.search(r"(?:^|[\\/])tests(?:[\\/]|$)", word) for word in words):
                errors.append(f"{relative}:{number}: loads a file from tests/.")
                continue
            sibling = (isinstance(target, ast.Call) and isinstance(target.func, ast.Attribute)
                       and target.func.attr == "with_name")
            if area == "tools" or sibling:
                continue
            seen.add((relative, owner))
            if (relative, owner) not in allowed:
                errors.append(f"{relative}:{number}: {owner}() loads a file outside its folder; list it with a "
                              "reason in tools/validate.py CROSS_LOADS or load a sibling through with_name().")
    for stale in sorted(set(allowed) - seen):
        errors.append(f"tools/validate.py CROSS_LOADS lists {stale[0]} {stale[1]}(), which loads no outside file.")
    return errors


def static_check_errors(root: Path) -> list[str]:
    """The S2 to S6 and A4 checks; each also runs alone from tests/test_static_checks.py."""
    errors = code_reference_errors(root) + owner_phrase_errors(root) + owner_location_errors(root)
    errors += path_reference_errors(root) + archive_errors(root) + import_boundary_errors(root)
    return errors


def directory_errors(root: Path, names: list[str]) -> list[str]:
    path = root / "skills/workflow/SKILLS.md"
    if not path.is_file():
        return ["Missing skill directory: skills/workflow/SKILLS.md"]
    rows = [line.strip("|").split("|") for line in path.read_text(encoding="utf-8").splitlines()
            if line.startswith("| `")]
    entries = [row[0].strip().strip("`") for row in rows]
    if sorted(entries) != sorted(names):
        missing = sorted(set(names) - set(entries))
        extra = sorted(set(entries) - set(names))
        duplicates = sorted({name for name in entries if entries.count(name) > 1})
        return [f"Skill directory states {len(entries)} skills but must list each registered skill exactly once. "
                f"Missing {missing}, unregistered {extra}, duplicate {duplicates}."]
    errors = []
    for name, row in zip(entries, rows):
        source = root / "skills" / name / "SKILL.md"
        if not source.is_file():
            errors.append(f"{name}: missing skill entry point")
            continue
        header = source.read_text(encoding="utf-8").split("\n---\n", 1)[0]
        mode = "Explicit" if "disable-model-invocation: true" in header else "Automatic"
        if len(row) != 6 or not all(cell.strip() for cell in row) or row[1].strip() != mode:
            errors.append(f"{name}: check skill directory start mode, use, example, result and next step.")
    return errors


def validate_package(root: Path) -> list[str]:
    errors: list[str] = []
    root = root.resolve()
    for name in BASE_FILES:
        if not (root / name).is_file():
            errors.append(f"Missing required file: {name}")
    errors += manifest_entry_errors(root)
    if errors:
        return errors
    skill_names = registered_names(root)
    required = BASE_FILES + tuple(f"skills/{name}/{file}" for name in skill_names for file in ("SKILL.md", "agents/openai.yaml"))
    # Archived skills' licences live under docs/archive/, which the source checkout has and the shipped package
    # leaves out; there they are required, and every shipped licence is required everywhere.
    has_archive = (root / "docs/archive").is_dir()
    required += tuple(p for p in licence_files(root) if has_archive or not p.startswith("docs/archive/"))
    if any(not paths for _, paths in credit_rows(root)):
        errors.append("VENDORED-SKILLS.md: every credits row names its licence file in the third column.")
    for name in required:
        if not (root / name).is_file():
            errors.append(f"Missing required file: {name}")
    if errors:
        return errors

    plugin = {}
    try:
        plugin = json.loads((root / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        market = json.loads((root / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        if plugin.get("name") != "workflow-axa":
            errors.append("Plugin name must stay workflow-axa.")
        version = plugin.get("version", "")
        if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", version):
            errors.append("Plugin version must use the package's semantic-version format.")
        elif f"## {version} —" not in (root / "CHANGELOG.md").read_text(encoding="utf-8"):
            errors.append("Plugin version has no matching changelog entry.")
        entries = market.get("plugins", [])
        if len(entries) != 1 or entries[0].get("name") != "workflow-axa" or entries[0].get("source") != "./":
            errors.append("Marketplace must point to this one local plugin.")
    except (ValueError, TypeError, AttributeError, OSError) as exc:
        errors.append(f"Manifest error: {exc}")

    try:
        library = root / "skills/rule-maker/rules"
        rules = json.loads((library / "version.json").read_text(encoding="utf-8"))
        names = rules.get("files", [])
        actual = {p.name for p in library.glob("*.md")}
        if (rules.get("schema_version") != 1 or not isinstance(names, list)
                or any(not isinstance(name, str) or Path(name).name != name for name in names)
                or len(names) != len(set(names)) or set(names) != actual):
            errors.append("Shared rules manifest must list each bundled Markdown module exactly once.")
        elif rules.get("package_version") != plugin.get("version"):
            errors.append("Shared rules package version must match the plugin.")
        elif not isinstance(rules.get("sha256"), dict) or set(rules["sha256"]) != actual:
            errors.append("Shared rules hash inventory must match every bundled module.")
        else:
            for name in names:
                source = library / name
                if source.is_symlink() or hashlib.sha256(source.read_bytes()).hexdigest() != rules["sha256"][name]:
                    errors.append(f"Shared rules fingerprint mismatch: {name}")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        errors.append(f"Shared rules manifest error: {exc}")

    errors.extend(directory_errors(root, list(skill_names)))
    expected_skills = {root / f"skills/{name}/SKILL.md" for name in skill_names}
    if set((root / "skills").rglob("SKILL.md")) != expected_skills:
        errors.append(f"Exactly the {len(skill_names)} SKILL.md files plugin.json registers are required.")
    for name in skill_names:
        core = (root / f"skills/{name}/SKILL.md").read_text(encoding="utf-8")
        header = re.match(r'\A---\nname: ' + re.escape(name) + r'\ndescription: ("[^\n]+")\n(?:disable-model-invocation: true\n)?---\n', core)
        if not header:
            errors.append(f"{name}: skill metadata needs its name and JSON-quoted description.")
        else:
            try:
                description = json.loads(header[1])
                if not description.strip() or len(description) > 1024 or "<" in description or ">" in description:
                    errors.append(f"{name}: invalid description length/markup.")
            except ValueError as exc:
                errors.append(f"{name}: invalid quoted description: {exc}")
        metadata = (root / f"skills/{name}/agents/openai.yaml").read_text(encoding="utf-8")
        match = re.fullmatch(r'interface:\n  display_name: ("[^\n]+")\n  short_description: ("[^\n]+")\n'
                             r'(policy:\n  allow_implicit_invocation: false\n)?', metadata)
        user_only = "\ndisable-model-invocation: true\n" in core.split("\n---\n", 1)[0] + "\n"
        if not match:
            errors.append(f"{name}: unexpected minimal OpenAI metadata shape.")
        elif bool(match.group(3)) != user_only:
            errors.append(f"{name}: SKILL.md's disable-model-invocation and agents/openai.yaml's "
                          "allow_implicit_invocation: false must agree (both user-only, or neither).")
        else:
            try:
                if not all(json.loads(value).strip() for value in match.groups()[:2]):
                    errors.append(f"{name}: empty OpenAI display string.")
            except (ValueError, AttributeError) as exc:
                errors.append(f"{name}: invalid OpenAI string: {exc}")

    skill_roots = [root / f"skills/{name}" for name in skill_names]
    for path in sorted(root.rglob("*.md")):
        if any(part in IGNORED for part in path.relative_to(root).parts):
            continue
        text = path.read_text(encoding="utf-8-sig")
        text = re.sub(r"^```.*?^```[^\n]*$", "", text, flags=re.M | re.S)
        for target in re.findall(r"\[[^\]\n]*\]\(([^)\n]+)\)", text):
            target = target.strip().split(' "', 1)[0].strip("<>")
            parsed = urlsplit(target)
            if parsed.scheme or target.startswith("#") or not parsed.path:
                continue
            resolved = (path.parent / unquote(parsed.path)).resolve()
            if not resolved.is_relative_to(root) or not resolved.exists():
                errors.append(f"Broken/outside relative link in {path.relative_to(root)}: {target}")
            elif any(path.is_relative_to(sr) and not resolved.is_relative_to(sr) for sr in skill_roots):
                errors.append(f"Skill reference escapes the separately installable skill folder: {target}")

    errors += repeat_notes(root)  # A8: a paragraph repeated across skill files fails validation
    errors += flow_index_errors(root, skill_names)
    try:
        errors += vocabulary_errors(root)
        if SYNONYMS_FAIL:
            errors += synonym_findings(root)
    except (OSError, ValueError) as exc:
        errors.append(f"CONTEXT.md error: {exc}")
    try:
        errors += static_check_errors(root)
    except (OSError, ValueError, UnicodeError) as exc:
        errors.append(f"Static checks error: {exc}")

    try:
        rules_version = json.loads((root / "skills/rule-maker/rules/version.json").read_text(encoding="utf-8")).get(
            "rules_version", "")
        errors += doc_fact_errors(root, str(plugin.get("version", "")), str(rules_version),
                                  len(skill_names), len(licensed_skills(root)))
    except (OSError, ValueError, AttributeError) as exc:
        errors.append(f"Documentation facts error: {exc}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        errors = validate_package(args.root)
    except (OSError, UnicodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    try:
        notes = package_notes(args.root)
    except (OSError, UnicodeError, ValueError) as exc:
        notes = [f"advisory reports not produced: {exc}"]
    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        for note in notes:
            print(f"NOTE: {note}")
        return 1
    words = len((args.root / "skills/workflow/SKILL.md").read_text(encoding="utf-8").split())
    count = len(registered_names(args.root.resolve()))
    print(f"PASS: package structure, manifest consistency, minimal metadata, {count} local skills, relative links ({words} workflow words).")
    print("NOT RUN: Claude/Codex host validation and live behavioral evaluations.")
    for note in notes:
        print(f"NOTE: {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
