import json
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
health = runpy.run_path(str(ROOT / 'skills/workflow/scripts/hook_health.py'))


class Health(unittest.TestCase):
    def test_package_only(self):
        with patch('shutil.which', return_value=sys.executable):
            self.assertEqual([], list(health['problems'](ROOT)))

    def test_no_registration_or_alias(self):
        with TemporaryDirectory() as root, patch('shutil.which', return_value='WindowsApps/python.exe'), patch('subprocess.run') as probe:
            issues = list(health['problems'](Path(root)))
            self.assertEqual(2, len(issues))
            probe.assert_not_called()

    def test_failed_runtime(self):
        with patch('shutil.which', return_value='python'), patch('subprocess.run', side_effect=OSError):
            self.assertIn('runtime probe', next(health['problems'](ROOT)))

    def test_matcher_drift(self):
        for event in health['EVENTS']:
            data = json.loads((ROOT / 'hooks/hooks.json').read_text())
            data['hooks'][event][0]['matcher'] = 'Bash'
            with self.subTest(event=event), patch.object(Path, 'read_text', return_value=json.dumps(data)), patch('shutil.which', return_value=sys.executable):
                self.assertTrue(any(event in issue for issue in health['problems'](ROOT)))
    def test_runtime_versions(self):
        for version, valid in [(b'3 8', False), (b'3 9', False), (b'3 10', True), (b'3 14', True), (b'3', False)]:
            with self.subTest(version=version), patch('shutil.which', return_value='python'), patch('subprocess.run') as probe:
                probe.return_value.stdout = version
                self.assertEqual(valid, not list(health['problems'](ROOT)))
