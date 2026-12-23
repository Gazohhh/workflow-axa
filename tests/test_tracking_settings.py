"""T1 of docs/plans/2026-12-21-auto-time-and-task-logging: the per-service tracking settings (R1, R2, R15, A9).

The reader and the command line are tested for values. The refusals are tested through hooks/approval.py as a process
(the harness of test_approval_hook.py), because only that run shows what an agent in a workflow session is told."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_approval_hook import ROOT, ApprovalHookCase

SCRIPT = ROOT / "skills/workflow/scripts/settings.py"
spec = importlib.util.spec_from_file_location("workflow_axa_settings_tracking_test", SCRIPT)
settings = importlib.util.module_from_spec(spec)
spec.loader.exec_module(settings)

NOTHING = {"clockify": "off", "salt": "off", "parallel": "follow", "map": {}, "default": None, "board": None}


class TrackingReader(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / ".workflow-axa" / "settings.json"

    def put(self, data):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def cli(self, *args):
        return subprocess.run([sys.executable, "-X", "utf8", "-I", str(SCRIPT), "--file", str(self.file), *args],
                              capture_output=True, text=True, encoding="utf-8")

    def saved(self):
        return json.loads(self.file.read_text(encoding="utf-8"))

    def test_nothing_is_connected_without_a_usable_tracking_part(self):
        self.assertEqual(settings.tracking(self.file), NOTHING)  # no file
        for text in ("not json", "[]", '"on"', "{}", '{"css": "on"}', '{"tracking": null}', '{"tracking": []}',
                     '{"tracking": "clockify"}', '{"tracking": 7}'):
            with self.subTest(text=text):
                self.put(text)
                self.assertEqual(settings.tracking(self.file), NOTHING)

    def test_a_service_needs_its_own_entry_and_an_unreadable_mode_means_ask(self):
        self.put({"tracking": {"clockify": {"mode": "auto"}}})
        self.assertEqual(settings.tracking(self.file)["clockify"], "auto")
        self.assertEqual(settings.tracking(self.file)["salt"], "off")
        for entry in ({}, {"mode": "AUTO"}, {"mode": 1}, {"mode": None}, {"mode": ["auto"]}, {"mode": "sometimes"},
                      {"other": "auto"}):
            with self.subTest(entry=entry):
                self.put({"tracking": {"salt": entry}})
                self.assertEqual(settings.tracking(self.file)["salt"], "ask")
        for entry in (None, False, "auto", 3, ["auto"]):  # not an entry at all: damaged, so nothing connected
            with self.subTest(entry=entry):
                self.put({"tracking": {"salt": entry}})
                self.assertEqual(settings.tracking(self.file)["salt"], "off")

    def test_the_services_change_independently(self):
        self.put({"tracking": {"clockify": {"mode": "auto"}, "salt": {"mode": "ask"}}})
        seen = settings.tracking(self.file)
        self.assertEqual((seen["clockify"], seen["salt"]), ("auto", "ask"))

    def test_parallel_mode_defaults_to_follow(self):
        for value in (None, "", "both", 1, ["single"], "SINGLE"):
            with self.subTest(value=value):
                self.put({"tracking": {"parallel": value}})
                self.assertEqual(settings.tracking(self.file)["parallel"], "follow")
        self.put({"tracking": {"parallel": "single"}})
        self.assertEqual(settings.tracking(self.file)["parallel"], "single")

    def test_map_default_and_board_keep_only_usable_text(self):
        self.put({"tracking": {"map": {"kemwell": "Kemwell", "": "x", "bad": 3, "ok": " Spaced ", "nul": None},
                               "default": "Work", "board": "abc-123"}})
        seen = settings.tracking(self.file)
        self.assertEqual(seen["map"], {"kemwell": "Kemwell", "ok": "Spaced"})
        self.assertEqual((seen["default"], seen["board"]), ("Work", "abc-123"))
        for broken in ({"map": [1, 2], "default": 5, "board": ["x"]}, {"map": "kemwell=Kemwell", "default": "",
                                                                       "board": "  "}):
            with self.subTest(broken=broken):
                self.put({"tracking": broken})
                self.assertEqual(settings.tracking(self.file), NOTHING)

    def test_the_css_reader_is_untouched_by_the_tracking_part(self):
        self.put({"css": "on", "tracking": {"clockify": {"mode": "auto"}}})
        self.assertEqual(settings.read(self.file), {"css": "on"})
        self.put({"tracking": {"clockify": {"mode": "auto"}}})
        self.assertEqual(settings.read(self.file), {"css": "off"})
        self.assertEqual(settings.spar_depth(self.file), ("normal", None))


class TrackingCommands(TrackingReader):

    def test_each_command_saves_its_value_and_keeps_everything_else(self):
        self.put({"css": "on", "future": 1, "spar": {"default_depth": "4"}, "tracking": {"later": True}})
        for args in (("clockify", "auto"), ("salt", "ask"), ("parallel", "single"), ("map", "kemwell", "Kemwell"),
                     ("map", "bkk", "BKK"), ("default", "Work"), ("board", "page-id-1")):
            with self.subTest(args=args):
                done = self.cli("tracking", *args)
                self.assertEqual(done.returncode, 0, done.stderr)
        saved = self.saved()
        self.assertEqual({k: saved[k] for k in ("css", "future", "spar")},
                         {"css": "on", "future": 1, "spar": {"default_depth": "4"}})
        self.assertEqual(saved["tracking"], {"later": True, "clockify": {"mode": "auto"}, "salt": {"mode": "ask"},
                                             "parallel": "single", "map": {"kemwell": "Kemwell", "bkk": "BKK"},
                                             "default": "Work", "board": "page-id-1"})
        self.assertEqual(settings.tracking(self.file), {"clockify": "auto", "salt": "ask", "parallel": "single",
                                                        "map": {"kemwell": "Kemwell", "bkk": "BKK"},
                                                        "default": "Work", "board": "page-id-1"})
        self.assertEqual(settings.read(self.file), {"css": "on"})

    def test_off_disconnects_a_service_and_changing_one_leaves_the_other(self):
        self.assertEqual(self.cli("tracking", "clockify", "auto").returncode, 0)
        self.assertEqual(self.cli("tracking", "salt", "ask").returncode, 0)
        self.assertEqual(self.cli("tracking", "clockify", "off").returncode, 0)
        seen = settings.tracking(self.file)
        self.assertEqual((seen["clockify"], seen["salt"]), ("off", "ask"))
        self.assertNotIn("clockify", self.saved()["tracking"])
        self.assertEqual(self.cli("tracking", "clockify", "ask").returncode, 0)
        self.assertEqual(settings.tracking(self.file)["clockify"], "ask")

    def test_a_map_keyword_is_replaced_not_duplicated(self):
        self.assertEqual(self.cli("tracking", "map", "kemwell", "Kemwell").returncode, 0)
        self.assertEqual(self.cli("tracking", "map", "kemwell", "Kemwell BV").returncode, 0)
        self.assertEqual(settings.tracking(self.file)["map"], {"kemwell": "Kemwell BV"})

    def test_bad_values_are_refused_and_change_nothing(self):
        self.put({"tracking": {"clockify": {"mode": "auto"}}})
        before = self.file.read_text(encoding="utf-8")
        for args in (("clockify", "yes"), ("clockify", "AUTO"), ("salt", ""), ("parallel", "both"), ("map", "x"),
                     ("map", "", "Kemwell"), ("map", "k", ""), ("map", "k", "bad\nname"), ("map", "k", "x" * 101),
                     ("default", ""), ("default", "a\tb"), ("board", ""), ("board", "has space"), ("board", "a/b"),
                     ("board", "x" * 129), ("nothing", "x"), ()):
            with self.subTest(args=args):
                refused = self.cli("tracking", *args)
                self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(self.file.read_text(encoding="utf-8"), before)

    def test_a_damaged_file_is_replaced_by_a_working_tracking_part(self):
        self.put("not json")
        self.assertEqual(self.cli("tracking", "salt", "auto").returncode, 0)
        self.assertEqual(settings.tracking(self.file)["salt"], "auto")

    def test_show_prints_the_tracking_part_and_keeps_its_other_keys(self):
        self.put({"css": "on", "tracking": {"clockify": {"mode": "auto"}, "map": {"kemwell": "Kemwell"}}})
        out = json.loads(self.cli("show").stdout)
        self.assertEqual(out["css"], "on")
        self.assertEqual(out["tracking"], {"clockify": "auto", "salt": "off", "parallel": "follow",
                                           "map": {"kemwell": "Kemwell"}, "default": None, "board": None})
        self.put("not json")
        shown = self.cli("show")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertEqual(json.loads(shown.stdout)["tracking"], NOTHING)

    def test_the_css_switch_and_spar_depth_keep_the_tracking_part(self):
        self.assertEqual(self.cli("tracking", "clockify", "auto").returncode, 0)
        self.assertEqual(self.cli("css", "on").returncode, 0)
        self.assertEqual(self.cli("spar", "depth", "7").returncode, 0)
        self.assertEqual(settings.tracking(self.file)["clockify"], "auto")
        self.assertEqual(settings.read(self.file), {"css": "on"})


def owner_command(tail: str) -> str:
    return f"python -X utf8 -I {SCRIPT.as_posix()} {tail}"


class TrackingIsOwnerOnly(ApprovalHookCase):
    """A9: an agent in a workflow session never changes the tracking settings, whatever the quoting or the options;
    the owner's own terminal is not a workflow session, so the same command works there (the command line tests above).
    The state folder of the tracker is written only by the hooks."""

    def approved(self):
        rows = self.presented()
        rows.owner("yes")
        return rows

    def test_every_form_of_the_tracking_commands_is_refused(self):
        for tail in ("tracking clockify auto", "tracking clockify off", "tracking salt ask", "tracking parallel single",
                     "tracking map kemwell Kemwell", "tracking default Work", "tracking board page-id-1",
                     '"tracking" "clockify" auto', "'tracking' 'salt' 'auto'", "--file C:/x/s.json tracking salt auto",
                     "--file=C:/x/s.json tracking salt auto", '--file "C:/x y/s.json" tracking salt auto',
                     "tracking   clockify   auto", "tracking\tclockify\tauto"):
            for tool in ("Bash", "PowerShell"):
                with self.subTest(tail=tail, tool=tool):
                    self.denied(self.approved(), "only the owner", "settings.py tracking", tool=tool,
                                data={"command": owner_command(tail)})

    def test_a_quoted_script_path_and_a_backslash_path_are_refused_too(self):
        windows = str(SCRIPT)
        for command in (f'python -X utf8 -I "{windows}" tracking clockify auto',
                        f"python -X utf8 -I '{windows}' tracking salt auto",
                        f"python -X utf8 -I {windows} tracking default Work",
                        "cd skills/workflow/scripts && python settings.py tracking board abc"):
            with self.subTest(command=command):
                self.denied(self.approved(), "only the owner", tool="Bash", data={"command": command})

    def test_reading_the_settings_and_help_stay_allowed(self):
        for tail in ("show", "show --root .", "--file C:/x/s.json show", "tracking --help",
                     "show --root C:/work/tracking", "init"):
            with self.subTest(tail=tail):
                self.allowed(self.approved(), tool="Bash", data={"command": owner_command(tail)})

    def test_the_existing_css_commands_are_judged_as_before(self):
        reason = self.denied(self.approved(), tool="Bash", data={"command": owner_command("css on")})
        self.assertNotIn("settings.py tracking", reason)

    def test_the_tracker_state_folder_is_written_only_by_the_hooks(self):
        home = self.base / "axa-home" / "tracker"
        for tool, data in (("Write", {"file_path": str(home / "state.json"), "content": "{}"}),
                           ("Write", {"file_path": str(home / "sub" / "x.json"), "content": "{}"}),
                           ("Bash", {"command": f"rm -rf {home.as_posix()}"}),
                           ("Bash", {"command": f"rm {(home / 'state.json').as_posix()}"})):
            with self.subTest(tool=tool, data=data):
                self.denied(self.approved(), "only the hooks write", tool=tool, data=data)

    def test_other_files_in_the_machine_folder_keep_their_old_rules(self):
        """Only the new folder is added: a name that merely starts with it, and the folder's parent, are not."""
        home = self.base / "axa-home"
        reason = self.run_hook(self.approved(), tool="Write", data={"file_path": str(home / "trackerish.txt"),
                                                                    "content": "x"})
        self.assertNotIn("only the hooks write", reason or "")


if __name__ == "__main__":
    unittest.main()
