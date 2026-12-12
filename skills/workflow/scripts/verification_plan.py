"""Read a verification plan as JSON on stdin from the project root. Never run commands."""
import hashlib
import json
import sys
from pathlib import Path

LEVELS = {"copy": 0, "presentation": 1, "behavior": 2, "business": 3,
          "concurrency": 4, "infrastructure": 4, "security": 4}
BUDGET = [30, 180, 300, 900, None, None]


def flag(data, name):
    value = data.get(name, False)
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be boolean")
    return value


def strings(data, name):
    items = data.get(name, [])
    if not isinstance(items, list) or not all(isinstance(s, str) and s.strip() for s in items):
        raise ValueError(f"{name} must be a list of non-empty strings")
    return items


def fingerprint(root, job):
    files = strings(job, "inputs")
    env = job.get("environment")
    if not files or not isinstance(env, str) or not env.strip() or not flag(job, "deterministic"):
        return None
    parts = [str(root), job["command"], env]
    for name in sorted(files):
        path = root / name
        try:
            if (Path(name).anchor or ".." in Path(name).parts or not path.is_file()
                    or not path.resolve(strict=True).is_relative_to(root)
                    or any(p.is_symlink() for p in (path, *path.parents) if p != root)):
                return None
            parts.extend([name, hashlib.sha256(path.read_bytes()).hexdigest()])
        except (OSError, RuntimeError):
            return None
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def plan(data, root):
    root = root.resolve()
    release = flag(data, "release")
    effects = strings(data, "effects")
    affected = set(strings(data, "affected"))
    unknown = not effects or not affected or any(e not in LEVELS for e in effects)
    level = 5 if release else 4 if unknown else max(LEVELS[e] for e in effects)
    rows = []
    total = 0
    unpriced = False
    for job in data["checks"]:
        command = job["command"]
        if not isinstance(command, str) or not command.strip():
            raise ValueError("missing command")
        required = flag(job, "required")
        later = flag(job, "release_only")
        fresh = flag(job, "fresh")
        covers = set(strings(job, "covers"))
        prior = job.get("previous", {})
        key = None
        if required or (release and later):
            action = "run"
        elif later:
            action = "defer"
        elif prior.get("result") == "failed":
            action = "run"
        elif not unknown and covers and covers.isdisjoint(affected):
            action = "outside"
        else:
            action = "run"
            if not (release or fresh or unknown):
                key = fingerprint(root, job)
                if key and prior.get("key") == key and prior.get("result") == "passed":
                    action = "verify evidence"
        seconds = job.get("seconds", prior.get("seconds"))
        if seconds is not None and (type(seconds) is not int or seconds < 0):
            raise ValueError("seconds must be a nonnegative integer")
        if action == "run":
            if seconds is None:
                unpriced = True
            else:
                total += seconds
        rows.append(dict(command=command, action=action, key=key, seconds=seconds))
    budget = BUDGET[level]
    return dict(level=level, checks=rows, known_serial_seconds=total, budget_seconds=budget,
                reassess=unknown or not any(r["action"] in ("run", "verify evidence") for r in rows) or unpriced or (budget is not None and total > budget))


if __name__ == "__main__":
    try:
        print(json.dumps(plan(json.load(sys.stdin), Path.cwd()), indent=2))
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        sys.exit(f"Invalid verification plan: {exc}")
