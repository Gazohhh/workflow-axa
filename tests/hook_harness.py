"""Run hooks/approval.py in this process instead of as a child process.

Every approval test used to start the hook as `python -X utf8 -I hooks/approval.py` (about 0.9 s each on Windows).
`InProcessHook` feeds the same event to the same module entry (`fast_allow`, then `main`) inside the test process,
with the same environment the process tests give the child (WORKFLOW_AXA_GATE_CACHE, WORKFLOW_AXA_SETTINGS,
WORKFLOW_AXA_HOME), and puts everything it changed back afterwards: os.environ, sys.stdin, sys.stdout, and the two
module-level values the gate reads once per process (CACHE_DIR at import, the signing key on first use).

`InProcessMixin` swaps the process run of an `ApprovalHookCase` (tests/test_approval_hook.py) for the in-process
one, so an existing case class can be run both ways. tests/test_hook_inprocess.py proves the two agree.

`run_gate` does the same for hooks/phase_gate.py (its `silent_event` fast path, then `main` with
`--hook-protocol=1` in sys.argv and the process's working folder when a test gives one). tests/test_phase_gate_hook.py
and tests/test_gate_regressions.py decide through it; each keeps a few process runs as smoke tests.

What it does not reproduce: `-I` isolation of the child (sys.path and user site), a crash that kills the interpreter,
and the hook's own `if __name__ == "__main__"` wiring. The legacy checker (run_legacy) still runs as a process.
Set WORKFLOW_AXA_TEST_HOOK_PROCESS=1 to run every one of these tests as a process again, as the host does.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks" / "approval.py"
MODULE_NAME = "workflow_axa_approval_inprocess"
GATE = ROOT / "hooks" / "phase_gate.py"
GATE_MODULE_NAME = "workflow_axa_phase_gate_inprocess"
PROCESS_ONLY = os.environ.get("WORKFLOW_AXA_TEST_HOOK_PROCESS") == "1"  # every run as the host's process
ENV_NAMES = ("WORKFLOW_AXA_GATE_CACHE", "WORKFLOW_AXA_SETTINGS", "WORKFLOW_AXA_HOME")
_LOCK = threading.Lock()  # one in-process hook call at a time: it swaps process-wide state


def load_approval():
    """hooks/approval.py as a module, loaded once per test process under its own name."""
    if MODULE_NAME not in sys.modules:
        spec = importlib.util.spec_from_file_location(MODULE_NAME, HOOK)
        module = importlib.util.module_from_spec(spec)
        sys.modules[MODULE_NAME] = module  # registered before it runs, as an imported module would be
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(MODULE_NAME, None)
            raise
    return sys.modules[MODULE_NAME]


def load_gate():
    """hooks/phase_gate.py as a module, loaded once per test process under its own name."""
    if GATE_MODULE_NAME not in sys.modules:
        spec = importlib.util.spec_from_file_location(GATE_MODULE_NAME, GATE)
        module = importlib.util.module_from_spec(spec)
        sys.modules[GATE_MODULE_NAME] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(GATE_MODULE_NAME, None)
            raise
    return sys.modules[GATE_MODULE_NAME]


def gate_process(event: dict, cache, process_cwd=None, gate: Path = GATE) -> dict | None:
    """The reference path for phase_gate.py: the hook as the host runs it. Its hookSpecificOutput, or None."""
    result = subprocess.run([sys.executable, "-X", "utf8", "-I", str(gate), "--hook-protocol=1"],
                            input=json.dumps(event), capture_output=True, text=True, encoding="utf-8", cwd=process_cwd,
                            env={**os.environ, "WORKFLOW_AXA_GATE_CACHE": str(cache)})
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["hookSpecificOutput"] if result.stdout.strip() else None


def run_gate(event: dict, cache, process_cwd=None) -> dict | None:
    """phase_gate.py's decision for one event, in this process (see the module docstring). Its hookSpecificOutput,
    or None when it allowed."""
    if PROCESS_ONLY:
        return gate_process(event, cache, process_cwd)
    module = load_gate()
    raw = json.dumps(event)
    with _LOCK, patched_environment({"WORKFLOW_AXA_GATE_CACHE": str(cache)}):
        if module.silent_event(raw):  # the process exits 0 here, before the heavy imports
            return None
        store = sys.modules["lib.state"]
        saved = store.CACHE_DIR, list(store._HOOK_KEY), sys.stdin, sys.argv, os.getcwd()
        store.CACHE_DIR = Path(str(cache))  # read from the environment at import
        store._HOOK_KEY.clear()
        out = io.StringIO()
        try:
            sys.stdin, sys.argv = io.StringIO(raw), [str(GATE), "--hook-protocol=1"]
            if process_cwd:
                os.chdir(process_cwd)
            with contextlib.redirect_stdout(out):
                code = module.main()
        finally:
            store.CACHE_DIR, sys.stdin, sys.argv = saved[0], saved[2], saved[3]
            store._HOOK_KEY[:] = saved[1]
            os.chdir(saved[4])
    assert code in (0, None), code
    text = out.getvalue()
    return json.loads(text)["hookSpecificOutput"] if text.strip() else None


def reason_of(output: str) -> str | None:
    """The refusal reason in a hook's stdout, or None when it allowed (no output)."""
    if not output.strip():
        return None
    return json.loads(output)["hookSpecificOutput"]["permissionDecisionReason"]


@contextlib.contextmanager
def patched_environment(values: dict[str, str]):
    saved = {name: os.environ.get(name) for name in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for name, old in saved.items():
            if old is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = old


class InProcessHook:
    """Callable: event dict -> refusal reason (str) or None. One instance per test (its cache, settings and home)."""

    def __init__(self, cache: str | os.PathLike, settings: str | os.PathLike, home: str | os.PathLike):
        self.env = {"WORKFLOW_AXA_GATE_CACHE": str(cache), "WORKFLOW_AXA_SETTINGS": str(settings),
                    "WORKFLOW_AXA_HOME": str(home)}
        self.returncode: int | None = None

    def __call__(self, event: dict) -> str | None:
        return reason_of(self.output(json.dumps(event)))

    def output(self, raw: str) -> str:
        """The hook's stdout for this raw stdin, as the process would print it."""
        module = load_approval()
        with _LOCK, patched_environment(self.env):
            if module.fast_allow(raw):  # the process exits 0 here, before the heavy imports
                self.returncode = 0
                return ""
            store = module.store  # lib/state.py
            saved_cache, saved_key = store.CACHE_DIR, list(store._HOOK_KEY)
            saved_stdin = sys.stdin
            store.CACHE_DIR = Path(self.env["WORKFLOW_AXA_GATE_CACHE"])  # read from the environment at import
            store._HOOK_KEY.clear()  # the key lives in this call's home
            out = io.StringIO()
            try:
                sys.stdin = io.StringIO(raw)
                with contextlib.redirect_stdout(out):
                    self.returncode = module.main()
            finally:
                sys.stdin = saved_stdin
                store.CACHE_DIR = saved_cache
                store._HOOK_KEY[:] = saved_key
        return out.getvalue()


def run_subprocess(event: dict, cache, settings, home) -> str | None:
    """The reference path: the hook as the host runs it."""
    done = subprocess.run([sys.executable, "-X", "utf8", "-I", str(HOOK)], input=json.dumps(event),
                          capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "WORKFLOW_AXA_GATE_CACHE": str(cache),
                               "WORKFLOW_AXA_SETTINGS": str(settings), "WORKFLOW_AXA_HOME": str(home)})
    if done.returncode != 0:
        raise AssertionError(f"hook exited {done.returncode}: {done.stderr[-500:]}")
    return reason_of(done.stdout)


class InProcessMixin:
    """Mix in before ApprovalHookCase: run_hook calls the hook in this process instead of starting one."""

    def run_hook(self, rows, **kwargs):
        if PROCESS_ONLY:
            return super().run_hook(rows, **kwargs)
        hook = InProcessHook(self.cache, self.settings, self.base / "axa-home")
        reason = hook(self.event(rows, **kwargs))
        self.assertEqual(hook.returncode, 0)
        return reason


def process_smoke(base: type, keep: tuple[str, ...], patches: dict | None = None, **overrides) -> type:
    """A subclass of the test class `base` that runs only the tests named in `keep`, as real hook processes: each
    module-level runner in `patches` ({"module.name": process runner}) is swapped in for the test, and `overrides`
    replace methods (e.g. run_hook=ApprovalHookCase.run_hook). The other inherited tests are set to None, which the
    unittest loader skips, so the in-process class keeps the coverage and this one keeps the process path honest."""
    from unittest import mock
    missing = [name for name in keep if not callable(getattr(base, name, None))]
    if missing:
        raise AttributeError(f"{base.__name__} has no test {missing}")
    hidden = {name: None for name in dir(base) if name.startswith("test") and name not in keep}

    def setUp(self):
        base.setUp(self)
        for target, runner in (patches or {}).items():
            patcher = mock.patch(target, runner)
            patcher.start()
            self.addCleanup(patcher.stop)
    body = {**hidden, **overrides, "setUp": setUp, "__module__": base.__module__,
            "__doc__": f"Process smoke: {', '.join(keep)} of {base.__name__}, run as the host starts the hook."}
    return type(f"{base.__name__}AsProcess", (base,), body)
