"""The live-host result rule for the tests of tests/behavioral/*.json, served from tools/grade_trace.py.

A case stays NOT_RUN until a host run is observed. Recording an observation must not fail the tests; recording one
without evidence must. tools/grade_trace.py result_problems() is the one definition: a result other than NOT_RUN
names the candidate it ran on and evidence that cites record IDs (O<n> or V<n>) found in the FINDINGS.md of the task
the evidence names (docs/plans/<task>). This module only re-exports it, with the default task a case file may use
when its evidence names none.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.grade_trace import RESULTS, result_problems  # noqa: E402

# spar.json's early evidence ("O3: ...") predates naming the task; those IDs belong to the /spar skill's own task.
DEFAULT_TASKS = {"spar.json": "docs/plans/2026-11-17-spar-skill"}

__all__ = ["RESULTS", "DEFAULT_TASKS", "evidence_problems", "assert_result"]


def evidence_problems(case: dict, default_task: str | None = None) -> list[str]:
    """What is wrong with this case's result; an empty list when it is well formed."""
    return result_problems(case, default_task)


def assert_result(case_test, case: dict, default_task: str | None = None) -> None:
    """Fail when the case's result is unknown, or recorded without a candidate and checkable evidence."""
    case_test.assertEqual(result_problems(case, default_task), [], case.get("id"))
