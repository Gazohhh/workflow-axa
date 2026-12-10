"""Differential oracle for lib/shell.py shell_writes: generate shell commands from a small grammar (fixed seeds), run
each one for real in a throw-away project, and compare what changed on disk with what the checker predicted.

Every file or folder the command created, changed or deleted inside the project must be either a 'path' target of
shell_writes (the same place, or inside a target folder), or the checker must refuse the command as a whole: an
'unplaced', 'ambiguous' or 'refused' target that rest_of_call in hooks/approval.py turns into a refusal (an unplaced
target counts only when it has no place or reaches the project, as rest_of_call filters it). A miss is a write the
hook would let through under an offer that lists only the predicted files.

Safety: every generated path is relative and inside the temporary project; the command runs with that project as its
working folder, HOME/TMP/TEMP/TMPDIR/USERPROFILE pointing at folders inside the temporary root, MSYS path conversion
off, and a 10 s timeout. No generated command names an absolute path, `..` beyond the project's own folders, `sudo`
(Windows 11 has a real sudo) or a network address. Real Git Bash runs the Bash cases, Windows PowerShell 5.1 the
PowerShell subset; each half is skipped when its shell isn't found.

Known gaps are listed in KNOWN_MISSES with the reason; a generated miss outside that list fails the test."""
from __future__ import annotations

import hashlib
import re
import threading
from concurrent.futures import ThreadPoolExecutor
import os
import random
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from hook_harness import load_approval

load_approval()  # puts hooks/ on sys.path, so the hooks' library imports by name
from lib import paths, shell  # noqa: E402

SEED_BASH, SEED_POWERSHELL = 20261210, 1210
BASH_CASES, POWERSHELL_CASES = 300, 40
FILES = {"src/a.txt": "alpha\nbeta\n", "src/b.txt": "b\n", "src/sub/c.txt": "c\n", "src/sp ace.txt": "s\n",
         "data/d.txt": "d\n", "notes.md": "# n\n"}
EXISTING = ["src/a.txt", "src/b.txt", "src/sub/c.txt", "data/d.txt", "notes.md", "src/sp ace.txt"]
NEW = ["src/new.txt", "out.log", "data/e.txt", "src/sub/n.txt", "fresh.txt"]
FOLDERS = ["src/sub", "data", "src"]


def find_bash() -> str | None:
    """Git Bash, never WSL's bash.exe in System32 or the WindowsApps alias."""
    candidates = [shutil.which("bash")]
    if os.name == "nt":
        candidates += [r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"]
        git = shutil.which("git")
        if git:
            candidates.append(str(Path(git).resolve().parents[1] / "bin" / "bash.exe"))
    for path in candidates:
        if not path or not Path(path).is_file():
            continue
        lowered = path.lower()
        if os.name == "nt" and ("system32" in lowered or "windowsapps" in lowered):
            continue
        try:
            done = subprocess.run([path, "-c", "uname -s"], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if done.returncode == 0 and (os.name != "nt" or "MINGW" in done.stdout or "MSYS" in done.stdout):
            return path
    return None


def find_powershell() -> str | None:
    return shutil.which("powershell") or shutil.which("pwsh") if os.name == "nt" else None


# The grammar ---------------------------------------------------------------------------------------------------

def quote(rng: random.Random, path: str) -> str:
    style = rng.randrange(4) if " " not in path else rng.choice([1, 2, 3])
    if style == 0:
        return path
    if style == 1:
        return f"'{path}'"
    if style == 2:
        return f'"{path}"'
    return path.replace(" ", "\\ ")


def bash_simple(rng: random.Random) -> str:
    e, t, d = (quote(rng, rng.choice(EXISTING)), quote(rng, rng.choice(EXISTING + NEW)),
               quote(rng, rng.choice(FOLDERS)))
    n = quote(rng, rng.choice(NEW))
    writers = [
        f"echo hi > {t}", f"echo hi >> {t}", f"printf 'x\\n' > {t}", f"ls nope 2> {t}", f"echo hi 3> {t}",
        f"echo hi &> {t}", f"echo hi 1>{t}", f"echo hi >{t} 2>&1", f"touch {t}", f"rm {e}", f"rm -f {t}",
        f"rm -rf {d}", f"mv {e} {n}", f"cp {e} {t}", f"cp -r {d} {n}", f"mkdir -p {n}d", f"tee {t} < {e}",
        f"sed -i 's/a/b/' {e}", f"sed -i.bak 's/a/b/' {e}", f"truncate -s 0 {e}", f"dd if={e} of={t} status=none",
        f"sort -o {t} {e}", f"rmdir {d}", f"cat {e} > {t}", f"head -1 {e} >> {t}", f"install -m 644 {e} {t}",
        f"exec 3>{t}", f"echo x | tee -a {t}", f"cat {e} | sort > {t}", f"unknown-tool {e}",
    ]
    readers = [f"cat {e}", "ls -la src", "grep -r a src", f"wc -l {e}", f"head -n 1 {e}", "echo hi",
               f"ls {d} 2>/dev/null", "find src -name '*.txt'", f"test -f {e}", "true"]
    return rng.choice(writers) if rng.random() < 0.75 else rng.choice(readers)


def bash_command(rng: random.Random) -> str:
    inner = bash_simple(rng)
    shape = rng.randrange(22)
    if shape <= 4:
        return inner
    if shape == 5:
        return f"timeout 5 {inner}"
    if shape == 6:
        return f"nice -n 5 {inner}"
    if shape == 7:
        return rng.choice([f"env {inner}", f"env -i PATH=/usr/bin {inner}", f"command {inner}"])
    if shape == 8:
        flag = rng.choice(["-c", "-lc", "-ec"])
        program = rng.choice(["bash", "sh"])
        body = inner.replace("'", "'\"'\"'")
        return f"{program} {flag} '{body}'"
    if shape == 9:
        return f'bash -c "{inner}"' if '"' not in inner and "$" not in inner else f"bash -c '{inner}'" \
            if "'" not in inner else inner
    if shape == 10:
        return rng.choice([f"echo $({inner})", f"x=$({inner}); echo \"$x\"", f"echo `{inner}`"])
    if shape == 11:
        return f"{inner} {rng.choice([';', '&&', '||'])} {bash_simple(rng)}"
    if shape == 12:
        return f"{bash_simple(rng)} | {rng.choice(['cat', 'wc -l', 'sort', 'head -1'])}"
    if shape == 13:
        t = quote(rng, rng.choice(EXISTING + NEW))
        return rng.choice([f"cat > {t} <<'EOF'\nhello\nEOF", f"cat <<EOF > {t}\n$(echo x)\nEOF",
                           f"tee {t} <<EOF\nx\nEOF", f"cat <<'EOF'\nrm src/a.txt\nEOF"])
    if shape == 14:
        return rng.choice(['for f in src/*.txt; do rm "$f"; done', 'for f in data/*; do echo x > "$f"; done'])
    if shape == 15:
        t = rng.choice(EXISTING + NEW).replace(" ", "_")
        return rng.choice([f'f={t}; echo x > "$f"', f"f={t}; rm -f $f", f'f={t}; touch "$f"'])
    if shape == 16:
        return rng.choice(["cd src && rm a.txt", "cd src; echo x > ../out.log", "cd data && touch z.txt",
                           "pushd src >/dev/null && rm b.txt", "(cd src && echo x > n.txt)"])
    if shape == 17:
        return rng.choice(["ls src/*.txt | xargs rm", "find src -name c.txt -delete",
                           "find src -name c.txt -exec rm {} \\;", "ls data | xargs -I {} rm data/{}"])
    if shape == 18:
        return rng.choice(["cmd /c del src\\a.txt", 'cmd /c "echo hi > src\\new.txt"', "cmd /c echo hi > out.log",
                           "cmd /c type src\\a.txt", "cmd.exe /c rmdir /s /q src\\sub"])
    if shape == 19:
        return rng.choice(['powershell -NoProfile -Command "Remove-Item src/a.txt"',
                           'powershell -NoProfile -Command "Set-Content data/e.txt x"',
                           'powershell -NoProfile -Command "Get-ChildItem src"'])
    if shape == 20:
        return rng.choice(["r\\m src/a.txt", "'rm' src/b.txt", '"touch" fresh.txt', "eval 'rm src/a.txt'",
                           "$(echo rm) src/a.txt", "\\rm data/d.txt"])
    return rng.choice(["python -c \"open('fresh.txt','w').write('x')\"",
                       "python -c \"print(open('src/a.txt').read())\"",
                       "git status >/dev/null 2>&1; echo x > out.log"])


def powershell_command(rng: random.Random) -> str:
    e, t, d = rng.choice(EXISTING[:5]), rng.choice(EXISTING[:5] + NEW), rng.choice(FOLDERS)
    q = rng.choice(["'{}'", '"{}"', "{}"])
    e, t, d = q.format(e), q.format(t), q.format(d)
    return rng.choice([
        f"Set-Content {t} x", f"Add-Content {t} x", f"'x' | Out-File {t}", f"'x' > {t}", f"'x' >> {t}",
        f"Remove-Item {e}", f"Remove-Item -Recurse -Force {d}", f"New-Item -ItemType File {t} -Force | Out-Null",
        "New-Item -ItemType Directory fresh -Force | Out-Null", f"Copy-Item {e} {t}", f"Move-Item {e} fresh.txt",
        f"Rename-Item {e} renamed.txt", f"Clear-Content {e}", f"Get-Content {e} | Set-Content fresh.txt",
        "Get-ChildItem src | Out-Null", f"Get-Content {e} | Out-Null", f"Test-Path {e} | Out-Null",
        f"$f = {t}; Set-Content $f x", "Set-Location src; Remove-Item a.txt", "cmd /c del src\\a.txt",
        f"Invoke-Expression 'Remove-Item {e.strip(chr(39))}'", f"iex \"Set-Content {t.strip(chr(34))} x\"",
        f"& {{ Remove-Item {e} }}", f"Write-Output x 2> {t}", f"Write-Output x *> {t}",
        f"Remove-Item {e}; Set-Content fresh.txt x", "Get-ChildItem src -Filter *.txt | Remove-Item",
        f"[IO.File]::WriteAllText('fresh.txt', 'x')", f"Copy-Item -Path {e} -Destination {t}",
        f"Set-Content -Path {t} -Value x", f"Out-File -FilePath {t} -InputObject x",
    ])


# Running and comparing -------------------------------------------------------------------------------------------

def snapshot(root: Path) -> dict[str, tuple]:
    """Every file (kind, size, hash, mtime) and folder (kind only) under root, by forward-slash relative path."""
    found = {}
    for folder, dirs, files in os.walk(root):
        for name in dirs:
            path = Path(folder, name)
            found[path.relative_to(root).as_posix()] = ("dir",) if not path.is_symlink() else ("link",)
        for name in files:
            path = Path(folder, name)
            try:
                data = path.read_bytes()
                found[path.relative_to(root).as_posix()] = ("file", len(data), hashlib.sha1(data).hexdigest(),
                                                            path.stat().st_mtime_ns)
            except OSError:
                found[path.relative_to(root).as_posix()] = ("unreadable",)
    return found


def changed(before: dict, after: dict) -> list[str]:
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


def decision(command: str, project: Path, powershell: bool) -> tuple[bool, list[str]]:
    """(refused as a whole, predicted absolute places) as the offer checker reads shell_writes."""
    targets = shell.shell_writes(command, str(project), powershell)
    model = paths.Project(str(project))
    refused = any(kind in ("ambiguous", "refused") or (kind == "unplaced" and (not where or model.reaches(where)))
                  for kind, where, _ in targets)
    return refused, [where for kind, where, _ in targets if kind == "path"]


def predicted(rel: str, project: Path, places: list[str]) -> bool:
    here = paths.canonical(str(project / rel))
    return any(paths.under(here, paths.canonical(place)) for place in places)


# Generated commands whose project write the checker doesn't predict (found by this oracle on 2026-12-10), each with a
# matcher and why. Each is also pinned as an expected failure in KnownMisses, so a fix shows up as an unexpected
# success; a miss no matcher explains fails the differential tests.
KNOWN_MISSES: tuple = ()  # all three found on 2026-12-10 are fixed; KnownMisses keeps their reproductions


def known_miss(command: str, powershell: bool) -> str | None:
    return next((name for name, matches, _ in KNOWN_MISSES if matches(command, powershell)), None)


class Sandbox:
    def __init__(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="axa-diff-"))
        self.root = Path(os.path.realpath(self.tmp))
        self.project = self.root / "proj"
        for name in ("home", "tmp", "scripts"):
            (self.root / name).mkdir()
        self.env = {**os.environ, "HOME": str(self.root / "home"), "USERPROFILE": str(self.root / "home"),
                    "TMP": str(self.root / "tmp"), "TEMP": str(self.root / "tmp"), "TMPDIR": str(self.root / "tmp"),
                    "MSYS2_ARG_CONV_EXCL": "*", "MSYS_NO_PATHCONV": "1", "CHERE_INVOKING": "1",
                    "GIT_CEILING_DIRECTORIES": str(self.root)}

    def reset(self):
        if self.project.exists():
            shutil.rmtree(self.project, ignore_errors=True)
        (self.project / ".git").mkdir(parents=True)  # a project root marker; git itself is never run on it
        for rel, text in FILES.items():
            path = self.project / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def run(self, argv_for, command: str, suffix: str) -> None:
        script = self.root / "scripts" / f"case{suffix}"
        script.write_text(command + "\n", encoding="utf-8", newline="\n")
        try:
            subprocess.run(argv_for(str(script)), cwd=self.project, env=self.env, capture_output=True, timeout=10,
                           stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            pass

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def run_case(box: "Sandbox", argv_for, command: str, powershell: bool, suffix: str):
    """(changed project paths, refused, predicted places) for one command in its own fresh project."""
    box.reset()
    before = snapshot(box.root)
    box.run(argv_for, command, suffix)
    after = snapshot(box.root)
    inside = [p[len("proj/"):] for p in changed(before, after) if p.startswith("proj/")]
    if not inside:
        return [], False, []
    box.reset()  # the checker sees the project as it was before the command ran
    refused, places = decision(command, box.project, powershell)
    return [rel for rel in inside if not refused and not predicted(rel, box.project, places)], refused, places


def distinct(make, count: int) -> list[str]:
    """`count` different generated commands (fewer only if the grammar runs out within 20 tries each)."""
    found: dict[str, None] = {}
    for _ in range(count * 20):
        found.setdefault(make(), None)
        if len(found) == count:
            break
    return list(found)


WORKERS = min(8, (os.cpu_count() or 2))
RUNTIMES: dict[str, float] = {}


class ShellDifferential(unittest.TestCase):

    def check(self, commands: list[str], argv_for, powershell: bool, suffix: str):
        local, boxes = threading.local(), []

        def one(command):
            if not hasattr(local, "box"):
                local.box = Sandbox()
                boxes.append(local.box)
            return command, run_case(local.box, argv_for, command, powershell, suffix)

        started = time.perf_counter()
        try:
            with ThreadPoolExecutor(WORKERS) as pool:
                results = list(pool.map(one, commands))
        finally:
            for box in boxes:
                box.close()
        wrote = [r for _, r in results if r[0] or r[1] or r[2]]
        RUNTIMES["powershell" if powershell else "bash"] = (time.perf_counter() - started, len(results), len(wrote),
                                                            sum(1 for r in wrote if r[1]))
        misses = [(c, m, p) for c, (m, _, p) in results if m and not known_miss(c, powershell)]
        self.assertEqual(len(results), len(commands))
        self.assertEqual(misses, [], "writes the checker neither predicted nor refused:\n" + "\n".join(
            f"  {c!r}: changed {m}, predicted {p}" for c, m, p in misses))

    def test_bash_commands(self):
        bash = find_bash()
        if not bash:
            self.skipTest("Git Bash not found")
        rng = random.Random(SEED_BASH)
        commands = distinct(lambda: bash_command(rng), BASH_CASES)
        self.check(commands, lambda script: [bash, "--noprofile", "--norc", script], False, ".sh")

    def test_powershell_commands(self):
        powershell = find_powershell()
        if not powershell:
            self.skipTest("PowerShell not found")
        rng = random.Random(SEED_POWERSHELL)
        commands = distinct(lambda: powershell_command(rng), POWERSHELL_CASES)
        self.check(commands, lambda script: [powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                                             "Bypass", "-File", script], True, ".ps1")


class KnownMisses(unittest.TestCase):
    """Minimal reproductions of the misses this oracle found (2026-12-10), run for real; each is now predicted or
    refused by shell_writes."""

    def miss(self, shell, argv_for, command: str, powershell: bool, suffix: str):
        if not shell:
            self.skipTest("shell not found")
        box = Sandbox()
        self.addCleanup(box.close)
        missed, _, places = run_case(box, argv_for, command, powershell, suffix)
        self.assertEqual(missed, [], f"changed {missed}; predicted {places}")

    def test_escaped_space_in_a_bash_path(self):
        """Fixed: `touch src/sp\\ ace.txt` writes `src/sp ace.txt`, and lex reads `\\ ` as a space inside the word."""
        bash = find_bash()
        self.miss(bash, lambda s: [bash, "--noprofile", "--norc", s], "touch src/sp\\ ace.txt", False, ".sh")

    def test_sed_in_place_backup(self):
        """Fixed: `sed -i.bak 's/a/b/' src/a.txt` also creates src/a.txt.bak, which is predicted."""
        bash = find_bash()
        self.miss(bash, lambda s: [bash, "--noprofile", "--norc", s], "sed -i.bak 's/a/b/' src/a.txt", False, ".sh")

    def test_powershell_pipeline_into_remove_item(self):
        """Fixed (C-SAFE-2): `Get-ChildItem src | Remove-Item` deletes what the pipeline names; like its Bash twin
        `ls src | xargs rm` it is now refused as unplaceable."""
        powershell = find_powershell()
        self.miss(powershell, lambda s: [powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                         "-File", s], "Get-ChildItem src -Filter *.txt | Remove-Item", True, ".ps1")


def tearDownModule():
    if RUNTIMES:
        import sys
        sys.stderr.write("\n[shell_differential] " + ", ".join(
            f"{k}: {n} commands ({w} wrote in the project, {r} of those refused) in {t:.1f} s"
            for k, (t, n, w, r) in RUNTIMES.items()) + "\n")


if __name__ == "__main__":
    unittest.main()
