"""Was every change of this task reviewed in the exact form it now has? (ticket T18 of
docs/plans/2026-11-15-workflow-redesign; it replaces the Stop hook's "Done without review" check.)

  completion_check.py baseline <root> <task-folder>          at the start of execution: the commit and the paths
                                                              already changed (the owner's or earlier work)
  completion_check.py snapshot <root> <task-folder> <path>…  before a review: the reviewed bytes, as S<n>
  completion_check.py check    <root> <task-folder>          before Done: exit 0 when every changed path is covered
  completion_check.py rebaseline <root> <task-folder> [<commit>] [--drop <path>]…
                                                              after the task moved (to a worktree branch): the new
                                                              base commit, an ancestor of HEAD, by default
                                                              `git merge-base HEAD origin/main`; run it while
                                                              nobody is editing the task's files

The record is <task-folder>/completion.json, written only by this script: `baseline` never overwrites it and a
snapshot never changes. `rebaseline` replaces only the base commit; the paths left out at the first baseline,
snapshots and review lines stay as they are. It refuses (exit 1) a commit that is not an ancestor of HEAD, and any
base under which a path the old base counted as this task's change would no longer count, unless every such path is
named with `--drop <path>` (one per path, reviewed or not). A path left out at the first baseline whose bytes now
equal the new base's drops too, and naming it removes it from that list. The refusal lists those paths. The old
base, the date and every path that dropped out are kept under "rebased".
The review result is one FINDINGS.md line per review:

  - Review S<n>: <reviewer> (independent|self) <passed|failed|pending>: <scope>

For each snapshot the latest such line counts; only `passed` covers it, and a self-review is named as such.
`check` exits 1 listing what isn't covered, and 2 when it can't decide (no baseline, no git).

`check` also prints a warning section, never blocking and never changing the exit code, when this task's diff of a
test file (against the base) may weaken a test: a removed or rewritten assertion (`assert…`, `self.assert…(`,
`expect(`; one whose only change is a number is judged by its tolerance instead), an added skip, xfail or focus marker (`@unittest.skip`, `expectedFailure`, `skipTest`,
`pytest.mark.skip`/`xfail`, `pytest.skip(`, `it.skip`, `test.skip`, `describe.skip`, `.only(`, `xit(`), a
loosened numeric tolerance (`places`, `delta`, `rel_tol`, `abs_tol`, `rel`, `abs`, `atol`, `rtol`, `tolerance`,
`epsilon`, `toBeCloseTo(x, n)`) or a deleted test file. It reads lines, not meaning: review each one.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

RECORD = "completion.json"
EXCLUDED = ("docs/plans/", ".artifacts/")
REVIEW = re.compile(r"^\s*[-*]\s*Review\s+(S\d+):\s*(.+?)\s+\((independent|self)\)\s+(passed|failed|pending)\b",
                    re.M | re.I)


TEST_FILE = re.compile(r"(?:^|/)(?:tests?|__tests__|spec|specs)/|(?:^|/)test_[^/]*\.py$|_test\.(?:py|go)$|"
                       r"\.(?:test|spec)\.[cm]?[jt]sx?$|Tests?\.(?:cs|java|kt)$", re.I)
ASSERTION = re.compile(r"^\s*(?:assert\b|(?:self\.|this\.)?assert\w*\s*\(|.*\bexpect\s*\()")
SKIP_MARKER = re.compile(r"@unittest\.skip|\bexpectedFailure\b|\bskipTest\s*\(|pytest\.mark\.(?:skip|xfail)|"
                         r"pytest\.(?:skip|xfail)\s*\(|\b(?:it|test|describe|context)\.(?:skip|only|todo)\b|"
                         r"\.only\s*\(|\bx(?:it|describe|test)\s*\(")
TOLERANCE = re.compile(r"\b(places|delta|rel_tol|abs_tol|rel|abs|atol|rtol|tol|tolerance|epsilon|eps)\s*[=:]\s*"
                       r"([0-9][0-9_]*(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)")
CLOSE_TO = re.compile(r"toBeCloseTo\s*\([^,()]*(?:\([^()]*\))?[^,()]*,\s*(\d+)")
DIGITS_TIGHTEN = {"places", "toBeCloseTo"}  # more digits is stricter; for the rest a bigger number is looser


class Unknown(Exception):
    """The check can't decide (exit 2)."""


class Refused(Exception):
    """A rebaseline that would hide task work; nothing was changed (exit 1)."""


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    if done.returncode != 0:
        raise Unknown(f"git {' '.join(args)} failed: {done.stderr.strip()[:200]}")
    return done.stdout


def digest(root: Path, rel: str) -> str:
    try:
        return hashlib.sha256((root / rel).read_bytes()).hexdigest()[:16]
    except FileNotFoundError:
        return "deleted"


def counted(rel: str) -> bool:
    return not rel.startswith(EXCLUDED)


def dirty(root: Path) -> set[str]:
    """Paths changed in the working tree or index, untracked files included (renames: both paths)."""
    out, parts = set(), git(root, "status", "--porcelain", "-z", "--untracked-files=all").split("\0")
    i = 0
    while i < len(parts):
        entry = parts[i]
        if len(entry) > 3:
            out.add(entry[3:])
            if entry[0] in "RC":  # the original path follows as its own field
                i += 1
                out.add(parts[i])
        i += 1
    return {p for p in out if p}


def since(root: Path, base: str) -> set[str]:
    """Paths whose content differs from the base commit (committed or not), renames as both paths, plus untracked."""
    out, parts = set(), git(root, "diff", "-M", "--name-status", "-z", base).split("\0")
    i = 0
    while i < len(parts) - 1:
        status = parts[i]
        if status[:1] in "RC":
            out.update((parts[i + 1], parts[i + 2]))
            i += 3
        else:
            out.add(parts[i + 1])
            i += 2
    out.update(p for p in git(root, "ls-files", "--others", "--exclude-standard", "-z").split("\0") if p)
    return out


def _load_task_lock():
    """The lock shared with record.py, from the sibling workflow skill (installed beside this one)."""
    path = Path(__file__).resolve().parents[2] / "workflow" / "scripts" / "task_lock.py"
    spec = importlib.util.spec_from_file_location("workflow_task_lock", path)
    if spec is None or not path.is_file():
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


task_lock = _load_task_lock()


@contextmanager
def locked(task: Path, wait: float = 10.0):
    """One writer at a time per task: every read-validate-write of the record holds this lock."""
    lock = task / (RECORD + ".lock")
    if task_lock is None:
        raise Unknown("the workflow skill's scripts/task_lock.py is missing; install the whole workflow-axa package")
    token = task_lock.new_token()
    try:
        task_lock.acquire(lock, token, wait=wait)
    except task_lock.Busy:
        raise Unknown(f"{lock} is held by another call; retry, or remove it if no call is running") from None
    except OSError as exc:
        raise Unknown(f"can't lock {task} ({exc})") from None
    try:
        yield
    finally:
        task_lock.release(lock, token)


def load(task: Path) -> dict:
    try:
        data = json.loads((task / RECORD).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Unknown(f"no baseline in {task / RECORD}; run `completion_check.py baseline` when execution starts")
    except (OSError, ValueError) as exc:
        raise Unknown(f"{task / RECORD} can't be read ({exc})")
    if not (isinstance(data, dict) and isinstance(data.get("base"), str) and isinstance(data.get("dirty"), dict)
            and isinstance(data.get("snapshots"), dict)
            and all(isinstance(v, dict) for v in data["snapshots"].values())):
        raise Unknown(f"{task / RECORD} is damaged (not the structure this script writes)")
    return data


def save(task: Path, data: dict) -> None:
    path = task / RECORD
    temporary = path.with_suffix(f".{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def baseline(root: Path, task: Path) -> dict:
    with locked(task):
        if (task / RECORD).exists():
            raise Unknown(f"{task / RECORD} already has the baseline; it is never replaced")
        base = git(root, "rev-parse", "HEAD").strip()
        data = {"schema": 1, "base": base, "dirty": {p: digest(root, p) for p in sorted(dirty(root)) if counted(p)},
                "snapshots": {}}
        save(task, data)
        return data


def ancestor(root: Path, commit: str, of: str) -> bool:
    done = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", commit, of], capture_output=True)
    return done.returncode == 0


def renewed_record(root: Path, data: dict, base: str) -> dict:
    """The record under `base`: a path left out at the first baseline whose bytes now equal the base's leaves `dirty`
    (an owner's edit elsewhere, clean here), so it stops counting instead of counting under both bases."""
    same = set(data["dirty"]) - since(root, base)
    return dict(data, base=base, dirty={rel: h for rel, h in data["dirty"].items() if rel not in same})


def dropped_paths(root: Path, data: dict, renewed: dict) -> list[str]:
    """The paths the record counts as this task's changes that the renewed record would not count."""
    kept = task_changes(root, renewed)
    return sorted(rel for rel in task_changes(root, data) if rel not in kept)


def rebaseline(root: Path, task: Path, commit: str | None = None, drops: tuple[str, ...] = ()) -> dict:
    """Move the base to an ancestor of HEAD (default: the fork point with origin/main), keeping the dirty evidence.
    Every path that would stop counting as a task change must be named in `drops`, reviewed or not."""
    with locked(task):
        data = load(task)
        if commit is None:
            commit = git(root, "merge-base", "HEAD", "origin/main").strip()
        base = git(root, "rev-parse", "--verify", "--quiet", commit + "^{commit}").strip()
        if not ancestor(root, base, "HEAD"):
            raise Refused(f"{commit} is not an ancestor of HEAD; the base stays {data['base'][:12]}")
        renewed = renewed_record(root, data, base)
        dropped = dropped_paths(root, data, renewed)
        named = {d.replace("\\", "/").removeprefix("./") for d in drops}
        missing, stray = [rel for rel in dropped if rel not in named], sorted(named - set(dropped))
        if missing or stray:
            raise Refused(
                (f"under {commit} these changes would no longer count as this task's: {', '.join(missing)}; "
                 "name each with --drop <path>" if missing else "")
                + ("; " if missing and stray else "")
                + (f"--drop names a path this does not drop: {', '.join(stray)}" if stray else "")
                + f"; the base stays {data['base'][:12]}")
        renewed.setdefault("rebased", []).append({"base": data["base"], "date": time.strftime("%Y-%m-%d"),
                                                  "dropped": dropped})
        save(task, renewed)
        return renewed


def snapshot(root: Path, task: Path, paths: list[str]) -> str:
    with locked(task):
        return _snapshot(root, task, paths)


def _snapshot(root: Path, task: Path, paths: list[str]) -> str:
    data = load(task)
    rels = []
    for path in paths:
        rel = Path(os.path.relpath(Path(path).resolve() if Path(path).is_absolute() else (root / path).resolve(),
                                   root.resolve())).as_posix()
        if rel.startswith("../"):
            raise Unknown(f"{path} is outside {root}")
        rels.append(rel)
    sid = f"S{len(data['snapshots']) + 1}"
    data["snapshots"][sid] = {p: digest(root, p) for p in rels}
    save(task, data)
    return sid


def task_changes(root: Path, data: dict) -> dict[str, str]:
    """This task's changes: the paths now different from the base, and the paths dirty at the baseline whose bytes
    are no longer what they were then (restored or deleted included). The rest of the owner's edits are left out."""
    now = since(root, data["base"]) | set(data["dirty"])
    changed = {}
    for rel in sorted(p for p in now if counted(p)):
        current = digest(root, rel)
        if rel in data["dirty"]:
            if current != data["dirty"][rel]:
                changed[rel] = current
        else:
            changed[rel] = current
    return changed


def reviews(task: Path) -> dict[str, tuple[str, str, str]]:
    """The latest review line per snapshot: (reviewer, independent|self, passed|failed|pending)."""
    try:
        text = (task / "FINDINGS.md").read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise Unknown(f"FINDINGS.md can't be read ({exc})")
    latest = {}
    for sid, reviewer, kind, result in REVIEW.findall(text):
        latest[sid.upper()] = (reviewer.strip(), kind.lower(), result.lower())
    return latest


def check(root: Path, task: Path) -> tuple[list[str], list[str]]:
    """(problems, self-only notes) for the task's current changes."""
    data = load(task)
    results = reviews(task)
    problems, notes = [], []
    order = sorted(data["snapshots"], key=lambda sid: int(sid[1:]))
    for rel, current in task_changes(root, data).items():
        holding = [sid for sid in order if data["snapshots"][sid].get(rel) == current]
        if holding:
            latest = holding[-1]  # the newest snapshot of this exact version decides, its review pending until recorded
            reviewer, kind, result = results.get(latest, ("", "", "pending"))
            if result == "passed":
                if kind == "self":
                    notes.append(f"{rel}: self-reviewed only ({latest})")
                continue
            state = result if latest in results else "has no review line yet"
            problems.append(f"{rel}: its newest snapshot of this version, {latest}, {state}; it needs a passed review")
        elif any(rel in hashes for hashes in data["snapshots"].values()):
            problems.append(f"{rel}: changed after its last review snapshot; snapshot it and review it again")
        else:
            problems.append(f"{rel}: changed by this task and never reviewed")
    return problems, notes


def _tolerances(line: str) -> dict[str, float]:
    found = {name: float(value.replace("_", "")) for name, value in TOLERANCE.findall(line)}
    closer = CLOSE_TO.search(line)
    if closer:
        found["toBeCloseTo"] = float(closer[1])
    return found


def _shape(line: str) -> str:
    return re.sub(r"[0-9][0-9_.eE+-]*", "#", line.strip())


def weakening(root: Path, task: Path) -> list[str]:
    """Warnings about this task's test diffs (see the module text). Never raises Unknown: a diff it can't read
    becomes a warning of its own."""
    try:
        data = load(task)
        changes = task_changes(root, data)
    except (Unknown, OSError, ValueError) as exc:
        return [f"the test-weakening check was skipped ({exc})"]
    out = []
    for rel, current in changes.items():
        if not TEST_FILE.search(rel):
            continue
        if current == "deleted":
            out.append(f"{rel}: test file deleted")
            continue
        try:
            diff = git(root, "diff", "--no-color", "--no-ext-diff", "-U0", data["base"], "--", rel)
            if not diff.strip() and not git(root, "ls-files", "--", rel).strip():  # untracked: every line is added
                text = (root / rel).read_text(encoding="utf-8", errors="replace")
                diff = "".join("+" + line + "\n" for line in text.splitlines())
        except (Unknown, OSError) as exc:
            out.append(f"{rel}: its diff can't be read ({exc})")
            continue
        removed = [line[1:] for line in diff.splitlines() if line.startswith("-") and not line.startswith("---")]
        added = [line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")]
        kept = {_shape(line) for line in added}  # the same line with other numbers is a change, judged below
        for line in removed:
            if ASSERTION.match(line) and _shape(line) not in kept:
                out.append(f"{rel}: assertion removed or changed: {line.strip()[:120]}")
        before = {line.strip() for line in removed}
        for line in added:
            if SKIP_MARKER.search(line) and line.strip() not in before:
                out.append(f"{rel}: skip, xfail or focus marker added: {line.strip()[:120]}")
        shapes = {}
        for line in removed:
            shapes.setdefault(_shape(line), []).append(line)
        for line in added:
            new = _tolerances(line)
            for old_line in shapes.get(_shape(line), []):
                old = _tolerances(old_line)
                for name in new.keys() & old.keys():
                    looser = new[name] < old[name] if name in DIGITS_TIGHTEN else new[name] > old[name]
                    if looser:
                        out.append(f"{rel}: tolerance loosened ({name} {old[name]:g} -> {new[name]:g}): "
                                   f"{line.strip()[:120]}")
    return out


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[0] not in ("baseline", "snapshot", "check", "rebaseline"):
        print(__doc__)
        return 2
    root, task = Path(argv[1]), Path(argv[2])
    task = task if task.is_absolute() else root / task
    try:
        if argv[0] == "baseline":
            data = baseline(root, task)
            print(f"baseline {data['base'][:12]}; {len(data['dirty'])} path(s) already changed are left out")
        elif argv[0] == "rebaseline":
            rest, commits, drops = argv[3:], [], []
            while rest:
                word = rest.pop(0)
                if word == "--drop":
                    if not rest:
                        raise Unknown("--drop needs a path")
                    drops.append(rest.pop(0))
                else:
                    commits.append(word)
            if len(commits) > 1:
                raise Unknown("give at most one commit")
            data = rebaseline(root, task, commits[0] if commits else None, tuple(drops))
            gone = data["rebased"][-1]["dropped"]
            print(f"baseline renewed: {data['base'][:12]}; the paths left out at the first baseline stay left "
                  "out while their bytes are unchanged" + (f"; no longer counted: {', '.join(gone)}" if gone else ""))
        elif argv[0] == "snapshot":
            if len(argv) < 4:
                raise Unknown("name the files handed to the reviewer")
            sid = snapshot(root, task, argv[3:])
            print(f"{sid}: give the reviewer this id; record `- Review {sid}: <reviewer> (independent|self) "
                  "<passed|failed|pending>: <scope>` in FINDINGS.md")
        else:
            problems, notes = check(root, task)
            for line in notes:
                print(f"note: {line}")
            for line in problems:
                print(f"not covered: {line}")
            warnings = weakening(root, task)
            if warnings:  # never blocking: the exit code stays what coverage decides
                print("warning: possible test weakening in this task's diff (not blocking; check each line):")
                for line in warnings:
                    print(f"warning: {line}")
            if problems:
                return 1
            print("every change of this task was reviewed in its current form")
    except Refused as exc:
        print(f"completion_check: refused: {exc}")
        return 1
    except (Unknown, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"completion_check: can't decide: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
