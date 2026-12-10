"""Property tests of the hooks' parsers, with fixed seeds (stdlib `random`; no new dependency):

- approval.read_only_command(c) => lib/shell.py shell_writes(c) names nothing it writes (the fast path never allows a
  command the full checker would refuse);
- lib/shell.py lex / segments / shell_writes never raise on random byte-ish text (unbalanced quotes, backslashes,
  unicode, control characters);
- every Windows spelling of a project file is inside the project, and agrees under lib/paths.py canonical (C-SAFE-3);
  look-alike places outside it never are;
- offers._covers agrees with a reference glob matcher written here, except the differences listed in
  COVERS_DIFFERENCES, each checked explicitly;
- approval.decide/fold: generated spellings of the closed approval forms all approve; refusal-carrying variants never
  do.
Each property runs a few hundred to a few thousand cases; the module runs in a few seconds."""
from __future__ import annotations

import os
import random
import re
import tempfile
import unittest
from pathlib import Path

from hook_harness import load_approval

approval = load_approval()  # also puts hooks/ on sys.path, so its library imports by name
from lib import commands, paths, shell  # noqa: E402
offers = approval.offers()


def mixed_case(rng: random.Random, text: str) -> str:
    return "".join(c.upper() if rng.random() < 0.5 else c.lower() for c in text)


class ReadOnlyCommandsWriteNothing(unittest.TestCase):
    """The fast path in approval.py allows a command before any transcript is read; shell_writes must agree."""

    PROGRAMS = sorted(commands.FAST_READ_PROGRAMS) + ["git"]
    GIT = sorted(commands.GIT_READS_FAST) + ["branch"]
    ARGS = ["src", "src/vat.ts", "-la", "-n", "5", "-r", "--color=never", "-name", "*.ts", "-type", "f", "-print",
            "vat", "'a b'", '"c d"', "README.md", "-Path", "x.txt", "--oneline", "-3", "HEAD", "--stat", "-v", "--list",
            "-a", "--show-current", "-Recurse", "-Filter", "*.md", "-maxdepth", "2", "-newer", "a", "-o", "-fprint",
            "-delete", "-exec", "--pre", "--output=x", "-c", "-l", ".", "..", "~", "C:/x", "/d/x", "D:\\y",
            "--files0-from=list", "-f", "-printf", "%p", "--", "-i", "-Encoding", "utf8", "-Stream", "s"]

    def commands(self, rng):
        for _ in range(3000):
            program = rng.choice(self.PROGRAMS)
            words = [mixed_case(rng, program) if rng.random() < 0.3 else program]
            if program == "git":
                words.append(rng.choice(self.GIT))
            words += [rng.choice(self.ARGS) for _ in range(rng.randint(0, 5))]
            yield rng.choice([" ", "  ", "\t"]).join(words)

    def test_a_read_only_command_has_no_write_target(self):
        rng = random.Random(20261210)
        here = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(here, ignore_errors=True))
        Path(here, "src").mkdir()
        Path(here, "src/vat.ts").write_text("x", encoding="utf-8")
        checked = 0
        for command in self.commands(rng):
            if not approval.read_only_command(command):
                continue
            checked += 1
            for powershell in (False, True):
                with self.subTest(command=command, powershell=powershell):
                    self.assertEqual(shell.shell_writes(command, here, powershell), [])
        self.assertGreater(checked, 500)


class ParsersNeverRaise(unittest.TestCase):

    PIECES = list("abc rm>|&;$`'\"\\(){}[]<-_./\n\r\t*?~#=%^@!,") + [
        "é", "\u202e", "\u00a0", "😀", "\x00", "\x1b", "$(", "${", "<<EOF\n", "<<'X'\n", "EOF\n", "2>", "3>&1", "&>",
        ">>", "|&", "&&", "||", "@'\n", "'@", '@"\n', "`n", "--%", "\\\\?\\", "C:\\", "/d/", "%TEMP%", "$env:X",
        "bash -c ", "cmd /c ", "powershell -Command ", "eval ", "xargs ", "-EncodedCommand ", "git commit -m "]

    def test_lex_segments_and_shell_writes_on_random_text(self):
        rng = random.Random(1210)
        here = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(here, ignore_errors=True))
        for _ in range(1500):
            text = "".join(rng.choice(self.PIECES) for _ in range(rng.randint(0, 30)))
            if rng.random() < 0.2:
                text = bytes(rng.randrange(256) for _ in range(rng.randint(0, 40))).decode("latin-1")
            for powershell in (False, True):
                with self.subTest(text=text, powershell=powershell):
                    tokens = shell.lex(text, powershell)
                    self.assertTrue(all(kind in ("w", "op") for kind, _ in tokens))
                    list(shell.segments(tokens))
                    list(shell.segments_with_inputs(tokens))
                    for kind, _, _ in shell.shell_writes(text, here, powershell):
                        self.assertIn(kind, ("path", "git", "ambiguous", "unplaced", "refused"))


@unittest.skipUnless(os.name == "nt", "drive letters and UNC spellings are Windows forms")
class PathSpellingsAgree(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(os.path.realpath(tmp.name))
        self.root = base / "proj"
        (self.root / ".git").mkdir(parents=True)
        (self.root / "src" / "deep").mkdir(parents=True)
        (self.root / "src" / "deep" / "x.ts").write_text("x", encoding="utf-8")
        (base / "proj-other").mkdir()
        (base / "projX").mkdir()
        self.project = paths.Project(str(self.root))
        self.base = base

    @staticmethod
    def spell(rng: random.Random, plain: str) -> str:
        """One random Windows spelling of an absolute drive path."""
        drive, rest = plain[0], plain[2:].replace("\\", "/")
        drive = rng.choice([drive.upper(), drive.lower()])
        rest = "".join(c.swapcase() if rng.random() < 0.3 else c for c in rest)
        form = rng.randrange(8)
        if form == 0:
            text = f"{drive}:{rest}"
        elif form == 1:
            text = f"/{drive.lower()}{rest}"  # Git Bash
        elif form == 2:
            text = f"\\\\?\\{drive}:{rest}"
        elif form == 3:
            text = f"\\\\.\\{drive}:{rest}"
        elif form == 4:
            text = f"\\\\localhost\\{drive}$" + rest
        elif form == 5:
            text = f"\\\\127.0.0.1\\{drive}$" + rest
        elif form == 6:
            text = f"\\\\?\\UNC\\{rng.choice(['localhost', 'LOCALHOST'])}\\{drive}$" + rest
        else:
            text = f"//?/{drive}:{rest}"
        if form == 1:
            return text  # Git Bash spellings keep forward slashes
        return "".join(rng.choice("/\\") if c in "/\\" and i > 2 else c for i, c in enumerate(text))

    def test_every_spelling_of_a_project_file_is_inside_and_canonically_equal(self):
        rng = random.Random(42)
        plain = str(self.root / "src" / "deep" / "x.ts")
        want = paths.canonical(plain)
        for _ in range(400):
            spelled = self.spell(rng, plain)
            with self.subTest(spelled=spelled):
                self.assertTrue(self.project.contains(spelled))
                self.assertEqual(paths.canonical(spelled), want)
                self.assertTrue(paths.under(paths.canonical(spelled), self.project.real_root()))

    def test_look_alike_places_outside_are_never_inside(self):
        rng = random.Random(43)
        outside = [str(self.base / "proj-other" / "x.ts"), str(self.base / "projX" / "x.ts"),
                   str(self.base / "x.ts"), str(self.root) + "-other\\x.ts"]
        for _ in range(300):
            spelled = self.spell(rng, rng.choice(outside))
            with self.subTest(spelled=spelled):
                self.assertFalse(self.project.contains(spelled))

    def test_dot_dot_out_of_the_project_is_outside(self):
        rng = random.Random(44)
        for _ in range(100):
            spelled = self.spell(rng, str(self.root / "src" / ".." / ".." / "proj-other" / "x.ts"))
            with self.subTest(spelled=spelled):
                self.assertFalse(self.project.contains(spelled))


def reference_glob(scope: str, entry: str) -> bool:
    """A conventional matcher for one offer path over one concrete relative file path: the same text; `dir/` covers
    everything under it; `*` and `?` stay inside one segment; a whole `**` segment matches zero or more segments."""
    if scope == entry:
        return True
    if scope.endswith("/"):
        return entry.startswith(scope) or entry == scope.rstrip("/")
    if "*" not in scope and "?" not in scope:
        return False
    parts = []
    for i, segment in enumerate(scope.split("/")):
        if segment == "**":
            parts.append(("**",))
            continue
        parts.append(re.escape(segment).replace(r"\*\*", r"\*").replace(r"\*", "[^/]*").replace(r"\?", "[^/]"))
    pattern = ""
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        if part == ("**",):
            pattern += ".*" if last else "(?:[^/]+/)*"
        else:
            pattern += part + ("" if last else "/")
    return re.fullmatch(pattern, entry) is not None


def covers_differences(scope: str, entry: str) -> set[str]:
    """The listed reasons (COVERS_DIFFERENCES) offers._covers may differ from reference_glob for this pair."""
    segments, found = scope.split("/"), set()
    if "*" in entry or "?" in entry or entry.endswith("/"):
        found.add("child-glob")  # _covers never lets a glob scope cover a glob or folder entry (C-OFFER-6)
    return found


# Known differences, each with the direction _covers takes. "stricter": _covers refuses what a conventional matcher
# allows (safe). "wider": _covers allows more; there is none since segment-wise globs (G1).
COVERS_DIFFERENCES = {"child-glob": "stricter"}


class CoversAgreesWithAReferenceGlob(unittest.TestCase):

    SEGMENTS = ["src", "tests", "a", "b", "vat.ts", "x.py", ".env", "deep", "*", "**", "?", "*.ts", "v?t.ts", "a*",
                "**.ts", "s**", "[x]", "a.b", "src-other"]
    NAMES = ["src", "tests", "a", "b", "vat.ts", "x.py", ".env", "deep", "vot.ts", "a1", "src-other", "[x]", "a.b",
             "x.ts", "srcx", "*.ts", "v?t.ts"]

    def scope(self, rng):
        text = "/".join(rng.choice(self.SEGMENTS) for _ in range(rng.randint(1, 4)))
        return text + "/" if rng.random() < 0.15 else text

    def entry(self, rng):
        return "/".join(rng.choice(self.NAMES) for _ in range(rng.randint(1, 4)))

    def test_covers_matches_the_reference_outside_the_listed_differences(self):
        rng = random.Random(326)
        seen = {}
        for _ in range(20000):
            scope, entry = self.scope(rng), self.entry(rng)
            got, want = offers._covers(scope, entry), reference_glob(scope, entry)
            if got == want:
                continue
            direction = "wider" if got else "stricter"
            reasons = {r for r in covers_differences(scope, entry) if COVERS_DIFFERENCES[r] == direction}
            with self.subTest(scope=scope, entry=entry, covers=got, reference=want):
                self.assertTrue(reasons, f"a {direction} difference that is not listed")
                for reason in reasons:
                    seen.setdefault(reason, (scope, entry))
        self.assertEqual(set(seen), set(COVERS_DIFFERENCES), "the generator should reach every listed difference")

    def test_the_listed_differences_by_example(self):
        self.assertTrue(offers._covers("src/**/*.ts", "src/vat.ts"))  # a whole `**` segment matches zero folders (G1)
        self.assertTrue(reference_glob("src/**/*.ts", "src/vat.ts"))
        self.assertTrue(offers._covers("src/**/*.ts", "src/a/vat.ts"))
        self.assertFalse(offers._covers("src**", "src-other/secret.ts"))  # `**` inside a name stays in that name (G1)
        self.assertFalse(reference_glob("src**", "src-other/secret.ts"))
        self.assertFalse(offers._covers("src/*", "src/a*"))  # a glob entry is never covered by a glob scope
        self.assertTrue(offers._covers("src/*", "src/*"))  # unless it is the same text
        self.assertTrue(offers._covers("src/", "src"))
        self.assertFalse(offers._covers("src/", "src-other/x"))
        self.assertFalse(offers._covers("src/*.ts", "src/a/vat.ts"))


class AnswerRecognition(unittest.TestCase):
    """decide() then fold() on generated owner answers to a presented offer."""

    TASK = "2026-12-10-props"
    TEXT = f"--- workflow-axa offer #1 (abc123) · task {TASK} · ws ---\nBehaviour: x\n`Offer #1 · abc123 · task {TASK}`"
    QUESTION = TEXT + "\n(question)"

    def rendering(self):
        return approval.Shown("", self.TEXT, self.QUESTION)

    def state_after(self, typed: str) -> tuple[list, object]:
        E = approval.Event
        events = [E("user", "u0", "/workflow-axa:workflow go"), E("task", "u1", self.TASK),
                  E("text", "u1", self.TEXT, time="2026-12-10T10:00:00.000Z"),
                  E("user", "u2", typed, time="2026-12-10T10:00:01.000Z")]
        facts = approval.decide(events, self.rendering(), 1, lambda text: False, self.TASK, here=True)
        return facts.facts, approval.fold({"now": facts})

    def state_after_button(self, value: str):
        E = approval.Event
        q = {"question": self.QUESTION, "options": [{"label": "Approve from this summary"}]}
        events = [E("task", "u1", self.TASK), E("question", "u1", tool_id="t1", questions=[q]),
                  E("answer", "u2", tool_id="t1", questions=[q], answers={self.QUESTION: value})]
        facts = approval.decide(events, self.rendering(), 1, lambda text: False, self.TASK, here=True)
        return approval.fold({"now": facts})

    @staticmethod
    def dress(rng, word: str, question: bool = False) -> str:
        """The word with emphasis, case, spacing and trailing punctuation varied. A `?` makes it a question, which
        never approves, so it appears only with `question` (then always)."""
        mark = rng.choice(["", "", "*", "**", "_", "__", "***"])
        tail = "".join(rng.choice(".!,;: ") for _ in range(rng.randint(0, 3)))
        if question:
            at = rng.randint(0, len(tail))
            tail = tail[:at] + "?" + tail[at:]
        word = mixed_case(rng, word)
        if rng.random() < 0.3:
            word = word.replace(" ", rng.choice(["  ", " \t", "\u00a0"]))
        return rng.choice(["", " ", "\n", "\t "]) + mark + word + mark + tail + rng.choice(["", " ", "\n", "\r\n"])

    def test_every_dressed_approval_form_approves(self):
        rng = random.Random(123)
        forms = sorted(approval.APPROVE_WORDS) + ["approve from this summary", "/approve 1", "/approve #1"]
        for _ in range(600):
            form = rng.choice(forms)
            typed = (rng.choice(["", " "]) + form) if form.startswith("/") else self.dress(rng, form)
            if "\u00a0" in typed:
                continue  # a no-break space is not whitespace to clean(); covered as a refusal below
            with self.subTest(typed=typed):
                facts, status = self.state_after(typed)
                kinds = [f[1] for f in facts]
                self.assertEqual(kinds[0], "approve")
                self.assertLessEqual(set(kinds), {"approve", "resume"})  # a typed approval also lifts a stop
                self.assertTrue(status.approved and not status.suspended and not status.stopped)

    def test_refusal_carrying_variants_never_approve(self):
        rng = random.Random(124)
        refusals = ["don't approve", "do not approve", "not yet", "not approved", "no", "nope", "wait",
                    "approve? not yet", "yes but not yet", "yes, but only the tests", "approve later",
                    "don't approve yet", "I don't approve", "never", "hold on", "stop", "approve both", "aprove",
                    "approve r1", "not ok", "yes\u00a0please", "go\u00a0ahead and stop"]
        for _ in range(400):
            typed = self.dress(rng, rng.choice(refusals))
            with self.subTest(typed=typed):
                facts, status = self.state_after(typed)
                self.assertNotIn("approve", [f[1] for f in facts])
                self.assertFalse(status.approved)

    def test_a_question_is_no_approval(self):
        """Fixed (found here, 2026-12-10): clean() strips a trailing `?`, so "ok?", "yes?" or "approve?" approved the
        offer. A message with a question mark is never an approval form, as control_intent reads a question."""
        for typed in ("ok?", "yes?", "approve?", "Go?", "**ok?**"):
            with self.subTest(typed=typed):
                facts, status = self.state_after(typed)
                self.assertFalse(status.approved)

    def test_every_dressed_approval_form_asked_as_a_question_approves_nothing(self):
        rng = random.Random(126)
        forms = sorted(approval.APPROVE_WORDS) + ["approve from this summary"]
        for _ in range(300):
            typed = self.dress(rng, rng.choice(forms), question=True)
            with self.subTest(typed=typed):
                facts, status = self.state_after(typed)
                self.assertNotIn("approve", [f[1] for f in facts])
                self.assertFalse(status.approved)

    def test_buttons_approve_only_as_their_exact_labels(self):
        rng = random.Random(125)
        for _ in range(200):
            label = rng.choice(["Approve from this summary", "Approve"])
            value = mixed_case(rng, label) + rng.choice(["", " (Recommended)", " (recommended)"]) + rng.choice(["", " ", "\n"])
            with self.subTest(value=value):
                self.assertTrue(self.state_after_button(value).approved)
        for value in ("Approve from this summary.", "Approve all", "Show review.html first", "Change something",
                      "Don't approve", "Approve (Recommended) later"):
            with self.subTest(value=value):
                self.assertFalse(self.state_after_button(value).approved)


if __name__ == "__main__":
    unittest.main()
