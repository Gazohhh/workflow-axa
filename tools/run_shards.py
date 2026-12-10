#!/usr/bin/env python3
"""Run the unit tests as parallel subprocesses and add up the results.

Every process runs the documented suite's command for one module (`python -X utf8 -m unittest
discover -s tests -p <module>.py -v` from the package root), so imports and paths match a serial
run. A module whose duration in tests/timings.json is over `--split-over` seconds is split into
units of whole test classes, or slices of one class's tests, chosen with unittest's `-k`; a class
split across processes runs its setUpClass in each. Units start longest first over `--jobs`
processes. SERIAL holds tests that assert wall-clock time: they run alone after the rest.
An unknown module's duration is the median of all recorded ones. On Python 3.12+ each process also
reports per-test durations (`--durations 0`); `--record` keeps those of a second or more, so the
split can balance slow tests instead of assuming equal ones.

`--shard K/N` keeps only the K-th of N module groups balanced by those durations, for CI jobs that
each run one group; every module lands in exactly one group. The combined output ends with
unittest's own "Ran N tests" and OK/FAILED lines (each unit's own are indented), so
tools/verification_summary.py can read a saved log (pass the real command with --tests-command).
Exit status: non-zero when any unit failed, crashed, timed out or ran no test. `--record` stores
the measured seconds per module (the sum of its units) in tests/timings.json.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIMINGS = Path("tests/timings.json")
# Module -> the test class that asserts wall-clock time (None: the whole module). Under a full parallel load these
# measure the machine, not the code. test_record_safety's eight parallel appends are the known intermittent test
# (tests/README.md); load makes it worse.
SERIAL: dict[str, str | None] = {"test_hook_speed": "ReadOnlyTiming", "test_record_safety": None}
DEFAULT_SECONDS = 30.0
DEFAULT_TIMEOUT = 1800
SPLIT_OVER = 60.0  # a module estimated above this many seconds is split
CHUNK = 30.0  # target seconds per unit of a split module
RECORD_TEST_OVER = 1.0  # per-test durations kept in tests/timings.json
DURATIONS = sys.version_info >= (3, 12)  # unittest --durations is new in 3.12
DURATION_LINE = re.compile(r"^\s*(\d+(?:\.\d+)?)s\s+\w+ \(([\w.]+)\)\s*$", re.M)
COUNT_LABELS = ("failures", "errors", "skipped", "expected failures", "unexpected successes")
LIST_TESTS = """\
import sys, unittest
def walk(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from walk(test)
        else:
            yield test.id()
print("\\n".join(walk(unittest.defaultTestLoader.discover("tests", pattern=sys.argv[1] + ".py"))))
"""


@dataclass(frozen=True)
class Unit:
    """One process: a whole module, or the tests of it that match `patterns` (unittest -k)."""
    module: str
    patterns: tuple[str, ...] = ()
    label: str = ""
    estimate: float = 0.0
    serial: bool = False

    @property
    def name(self) -> str:
        return f"{self.module}{self.label}"


@dataclass
class UnitResult:
    unit: Unit
    returncode: int
    output: str
    seconds: float
    ran: int = 0
    counts: dict[str, int] = field(default_factory=dict)
    durations: dict[str, float] = field(default_factory=dict)

    @property
    def module(self) -> str:
        return self.unit.module

    @property
    def ok(self) -> bool:
        failed = sum(self.counts.get(k, 0) for k in ("failures", "errors", "unexpected successes"))
        return self.returncode == 0 and self.ran > 0 and not failed


def discover(root: Path) -> list[str]:
    return sorted(path.stem for path in (root / "tests").glob("test_*.py"))


def parse_counts(output: str) -> tuple[int, dict[str, int]] | None:
    """unittest's "Ran N tests" and the labelled counts of its OK/FAILED line; None without that summary."""
    ran = re.search(r"^Ran (\d+) tests? in ", output, re.M)
    status = re.search(r"^(OK|FAILED)(?: \(([^)]*)\))?\s*$", output, re.M)
    if not ran or not status:
        return None
    counts: dict[str, int] = {}
    for part in (status[2] or "").split(","):  # labels hold spaces ("expected failures=2"): split on commas
        if "=" in part:
            key, value = part.rsplit("=", 1)
            if value.strip().isdigit():
                counts[key.strip()] = int(value)
    return int(ran[1]), counts


def parse_durations(output: str) -> dict[str, float]:
    """Per-test seconds from unittest's "Slowest test durations" section (Python 3.12+), by test id."""
    section = output.split("Slowest test durations", 1)
    return {m[2]: float(m[1]) for m in DURATION_LINE.finditer(section[1])} if len(section) == 2 else {}


def _timing_data(root: Path, key: str) -> dict[str, float]:
    try:
        data = json.loads((root / TIMINGS).read_text(encoding="utf-8"))
        return {str(k): float(v) for k, v in data.get(key, {}).items()}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def load_timings(root: Path) -> dict[str, float]:
    return _timing_data(root, "seconds")


def load_test_timings(root: Path) -> dict[str, float]:
    return _timing_data(root, "tests")


def estimate(modules: list[str], timings: dict[str, float]) -> dict[str, float]:
    default = statistics.median(timings.values()) if timings else DEFAULT_SECONDS
    return {m: timings.get(m, default) for m in modules}


def lpt(items: dict[str, float], bins: int) -> list[list[str]]:
    """Longest-processing-time-first: each item, longest first, joins the bin with the least total so far.
    Deterministic for the same inputs (ties break on name and bin index)."""
    groups: list[list[str]] = [[] for _ in range(max(1, bins))]
    totals = [0.0] * len(groups)
    for item in sorted(items, key=lambda k: (-items[k], k)):
        target = min(range(len(groups)), key=lambda i: (totals[i], i))
        groups[target].append(item)
        totals[target] += items[item]
    return groups


def partition(modules: list[str], seconds: dict[str, float], shards: int) -> list[list[str]]:
    return lpt({m: seconds[m] for m in modules}, shards)


def list_tests(module: str, root: Path) -> list[str]:
    """The module's test ids (module.Class.test), or [] when it cannot be loaded (its own run then reports why)."""
    try:
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", LIST_TESTS, module], cwd=root,
                              capture_output=True, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return []
    ids = done.stdout.decode("utf-8", "replace").split()
    if done.returncode or not ids or any(i.count(".") != 2 or not i.startswith(module + ".") for i in ids):
        return []
    return ids


def split_module(module: str, ids: list[str], seconds: float, chunk: float,
                 known: dict[str, float] | None = None, skip: frozenset[str] = frozenset()) -> list[Unit]:
    """Units of whole classes, or slices of a class bigger than one unit, balanced over ceil(seconds / chunk).
    A test's cost is its recorded duration, else an equal share of the module's unrecorded time. Ids in `skip` are
    left out; a class that loses one is named test by test, never by a whole-class pattern."""
    partial = {i.split(".")[1] for i in ids if i in skip}
    ids = [i for i in ids if i not in skip]
    if not ids:
        return []
    known = {i: known[i] for i in ids if i in (known or {})}
    unknown = len(ids) - len(known)
    share = max(seconds - sum(known.values()), 0.0) / unknown if unknown else 0.0
    cost = {i: known.get(i, share) for i in ids}
    classes: dict[str, list[str]] = {}
    for test_id in ids:
        _, cls, name = test_id.split(".")
        classes.setdefault(cls, []).append(name)
    serial_class = SERIAL.get(module)
    units = []
    if serial_class in classes:
        tests = classes.pop(serial_class)
        chosen = tuple(f"*.{serial_class}.{n}" for n in tests) if serial_class in partial else (f"*.{serial_class}.*",)
        units.append(Unit(module, chosen, f"[{serial_class}]",
                          sum(cost[f"{module}.{serial_class}.{n}"] for n in tests), True))
    pieces: dict[str, float] = {}
    patterns: dict[str, tuple[str, ...]] = {}
    for cls, names in classes.items():
        total = sum(cost[f"{module}.{cls}.{n}"] for n in names)
        if total <= chunk:
            pieces[cls] = total
            patterns[cls] = tuple(f"*.{cls}.{n}" for n in names) if cls in partial else (f"*.{cls}.*",)
            continue
        slices = lpt({n: cost[f"{module}.{cls}.{n}"] for n in names}, math.ceil(total / chunk))
        for index, part in enumerate(s for s in slices if s):
            key = f"{cls}#{index}"
            pieces[key] = sum(cost[f"{module}.{cls}.{n}"] for n in part)
            patterns[key] = tuple(f"*.{cls}.{name}" for name in part)
    total = sum(pieces.values())
    if not pieces:
        return units
    bins = [b for b in lpt(pieces, max(1, math.ceil(total / chunk))) if b]
    for index, group in enumerate(bins, 1):
        units.append(Unit(module, tuple(p for key in group for p in patterns[key]), f"[{index}/{len(bins)}]",
                          sum(pieces[key] for key in group)))
    return units


def plan(modules: list[str], root: Path, seconds: dict[str, float], jobs: int,
         split_over: float = SPLIT_OVER, chunk: float = CHUNK, skip: frozenset[str] = frozenset()) -> list[Unit]:
    """The units to run: whole modules, and split ones where splitting can help (more than one job). Test ids in
    `skip` are left out (quick_check's slow tests); a module holding one is split so the rest still runs."""
    # A module serial as a whole stays one unit; a module with one serial class is always split to run the rest.
    skipping = {test_id.split(".", 1)[0] for test_id in skip}
    splitting = [m for m in modules if (jobs > 1 or m in skipping)
                 and (SERIAL.get(m) or m in skipping or (m not in SERIAL and seconds[m] > split_over))]
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        listed = dict(zip(splitting, pool.map(lambda m: list_tests(m, root), splitting)))
    known = load_test_timings(root)
    units = []
    for module in modules:
        ids = listed.get(module)
        if ids:
            left = seconds[module] - sum(known.get(i, 0.0) for i in ids if i in skip)
            units += split_module(module, ids, max(left, 0.0), chunk, known, skip)
        else:
            units.append(Unit(module, estimate=seconds[module], serial=module in SERIAL))
    return units


def unit_command(unit: Unit) -> list[str]:
    command = [sys.executable, "-X", "utf8", "-m", "unittest", "discover", "-s", "tests", "-p", f"{unit.module}.py",
               "-v"] + (["--durations", "0"] if DURATIONS else [])
    for pattern in unit.patterns:
        command += ["-k", pattern]
    return command


def run_unit(unit: Unit, root: Path, timeout: float) -> UnitResult:
    start = time.perf_counter()
    try:
        done = subprocess.run(unit_command(unit), cwd=root, capture_output=True, timeout=timeout)
        code, output = done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")
    except subprocess.TimeoutExpired as exc:
        partial = (exc.stdout or b"") + (exc.stderr or b"")
        code, output = -1, partial.decode("utf-8", "replace") + f"\nTIMEOUT: {unit.name} ran over {timeout:.0f} s\n"
    except OSError as exc:
        code, output = -1, f"ERROR: could not start {unit.name}: {exc}\n"
    seconds = time.perf_counter() - start
    parsed = parse_counts(output)
    if parsed is None:
        return UnitResult(unit, code or 1, output + f"\nERROR: {unit.name} exited {code} without a unittest summary\n",
                          seconds, 0, {"errors": 1})
    return UnitResult(unit, code, output, seconds, *parsed, parse_durations(output))


def run_units(units: list[Unit], root: Path, jobs: int, timeout: float = DEFAULT_TIMEOUT,
              progress=None) -> list[UnitResult]:
    """Run each unit in its own process, `jobs` at a time, longest first; serial units afterwards, alone."""
    parallel = sorted((u for u in units if not u.serial), key=lambda u: (-u.estimate, u.name))
    serial = sorted((u for u in units if u.serial), key=lambda u: u.name)
    results: list[UnitResult] = []

    def finished(result: UnitResult) -> None:
        results.append(result)
        if progress:
            progress(result, len(results), len(units))

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        for future in as_completed([pool.submit(run_unit, u, root, timeout) for u in parallel]):
            finished(future.result())
    for unit in serial:
        finished(run_unit(unit, root, timeout))
    return sorted(results, key=lambda r: r.unit.name)


def run_modules(modules: list[str], root: Path, jobs: int, timeout: float = DEFAULT_TIMEOUT,
                seconds: dict[str, float] | None = None, progress=None) -> list[UnitResult]:
    seconds = seconds or estimate(modules, load_timings(root))
    return run_units(plan(modules, root, seconds, jobs), root, jobs, timeout, progress)


def summary(results: list[UnitResult], elapsed: float) -> tuple[str, bool]:
    """unittest-style closing lines for all results, and whether they count as a pass."""
    ran = sum(r.ran for r in results)
    counts = {label: sum(r.counts.get(label, 0) for r in results) for label in COUNT_LABELS}
    failed = counts["failures"] + counts["errors"] + counts["unexpected successes"]
    shown = ", ".join(f"{label}={counts[label]}" for label in COUNT_LABELS if counts[label])
    ok = not failed and ran > 0 and all(r.ok for r in results)
    status = ("OK" if ok else "FAILED") + (f" ({shown})" if shown else "")
    return f"{'-' * 70}\nRan {ran} tests in {elapsed:.3f}s\n\n{status}\n", ok


def demote(output: str) -> str:
    """Indent a unit's own "Ran N tests" and OK/FAILED lines, so a reader of the combined log (unittest's format,
    verification_summary.parse_unittest) sees only the closing totals."""
    return re.sub(r"^(?=Ran \d+ tests? in |OK\b|FAILED\b)", "  ", output, flags=re.M)


def progress_line(result: UnitResult, done: int, total: int) -> None:
    print(f"[{done}/{total}] {result.unit.name} {result.seconds:.1f}s {result.ran} tests "
          f"{'ok' if result.ok else 'FAILED'}", file=sys.stderr, flush=True)


def record(root: Path, results: list[UnitResult]) -> Path:
    path = root / TIMINGS
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    seconds = {str(k): float(v) for k, v in data.get("seconds", {}).items()}
    measured: dict[str, float] = {}
    for result in results:
        if result.ran:
            measured[result.module] = measured.get(result.module, 0.0) + result.seconds
    seconds.update({module: round(value, 1) for module, value in measured.items()})
    tests = {str(k): float(v) for k, v in data.get("tests", {}).items()}
    for result in results:
        for test_id, value in result.durations.items():
            if value >= RECORD_TEST_OVER:
                tests[test_id] = round(value, 1)
            else:
                tests.pop(test_id, None)
    data["note"] = ("Seconds per test module (the sum of its processes), written by tools/run_shards.py --record and "
                    "used only to order, split and balance parallel runs. Measured under parallel load, so higher "
                    "than a quiet serial run; a module missing here counts as the median.")
    data["seconds"] = dict(sorted(seconds.items()))
    data["tests"] = dict(sorted(tests.items()))
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def _shard(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)/(\d+)", value)
    if not match or not 1 <= int(match[1]) <= int(match[2]):
        raise argparse.ArgumentTypeError("use K/N with 1 <= K <= N, e.g. 2/4")
    return int(match[1]), int(match[2])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("modules", nargs="*", help="test modules to run (default: all tests/test_*.py)")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2, help="parallel processes (default: CPUs)")
    parser.add_argument("--shard", type=_shard, help="run only module group K of N, e.g. 2/4")
    parser.add_argument("--split-over", type=float, default=SPLIT_OVER,
                        help="split modules estimated above this many seconds (0: split all; a huge value: none)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="seconds per process")
    parser.add_argument("--list", action="store_true", help="print the groups and estimated seconds; run nothing")
    parser.add_argument("--quiet", action="store_true", help="print only the output of failing units")
    parser.add_argument("--record", action="store_true", help="store the measured durations in tests/timings.json")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    available = discover(root)
    unknown = [m for m in args.modules if m.removesuffix(".py") not in available]
    if unknown:
        parser.error(f"no such test module: {', '.join(unknown)}")
    modules = [m.removesuffix(".py") for m in args.modules] or available
    seconds = estimate(modules, load_timings(root))
    count = args.shard[1] if args.shard else 1
    groups = partition(modules, seconds, count)
    if args.list:
        for index, group in enumerate(groups, 1):
            if args.shard and index != args.shard[0]:
                continue
            print(f"shard {index}/{count}: {len(group)} modules, ~{sum(seconds[m] for m in group):.0f} s of work")
            for module in group:
                note = f" (serial: {SERIAL[module] or 'whole module'})" if module in SERIAL else ""
                print(f"  {module} ~{seconds[module]:.0f} s{note}")
        return 0
    selected = groups[args.shard[0] - 1] if args.shard else modules
    start = time.perf_counter()
    units = plan(selected, root, seconds, args.jobs, args.split_over)
    results = run_units(units, root, args.jobs, args.timeout, progress_line)
    elapsed = time.perf_counter() - start
    for result in results:
        if not args.quiet or not result.ok:
            print(f"===== {result.unit.name} ({result.seconds:.1f} s, exit {result.returncode}) =====")
            print(demote(result.output).rstrip("\n"))
    text, ok = summary(results, elapsed)
    failing = [r.unit.name for r in results if not r.ok]
    if failing:
        print(f"Failing units: {', '.join(failing)}")
    print(text, end="")
    if args.record:
        print(f"Recorded durations in {record(root, results)}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
