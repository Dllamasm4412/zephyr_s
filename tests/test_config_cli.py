"""Configuration precedence, CLI wiring and import isolation. No hardware, no LSL network."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from zephyr import config
from zephyr.cli import build_parser, main

from tests import test_zephyr_recording as recording_tests   # module import: avoids re-collecting its tests


class TestConfig(unittest.TestCase):
    def test_precedence(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'c.toml'
            f.write_text('[device]\naddress = "AA:AA:AA:AA:AA:AA"\nserial = "FILE"\n')
            self.assertEqual(config.resolve(config=f, environ={}), ('AA:AA:AA:AA:AA:AA', 'FILE'))
            env = {'ZEPHYR_ADDRESS': 'bb-bb-bb-bb-bb-bb', 'ZEPHYR_SERIAL': 'ENV'}
            self.assertEqual(config.resolve(config=f, environ=env), ('BB:BB:BB:BB:BB:BB', 'ENV'))
            self.assertEqual(config.resolve('CC:CC:CC:CC:CC:CC', 'ARG', config=f, environ=env),
                             ('CC:CC:CC:CC:CC:CC', 'ARG'))

    def test_missing_and_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            missing = Path(d) / 'none.toml'
            with self.assertRaises(FileNotFoundError):
                config.resolve(config=missing, environ={})
            with patch.object(config, 'DEFAULT_CONFIG', missing), self.assertRaisesRegex(SystemExit, 'No device address'):
                config.resolve(environ={})
        with self.assertRaises(SystemExit):
            config.resolve('not-an-address', environ={})

    def test_example_config_has_placeholder_only(self):
        text = (Path(__file__).parents[1] / 'config.example.toml').read_text()
        self.assertIn('00:00:00:00:00:00', text)


class TestCLI(unittest.TestCase):
    def test_commands_parse(self):
        p = build_parser()
        for argv in (['discover'], ['stream', '--address', 'AA:AA:AA:AA:AA:AA', '--record', '--label', 'rest'],
                     ['dashboard'], ['replay', 'x', '--output', 'y.csv'], ['validate', 'x']):
            self.assertTrue(callable(p.parse_args(argv).func))

    def test_stream_defaults_match_v06(self):
        a = build_parser().parse_args(['stream'])
        self.assertEqual((a.record_dir, a.label, a.record, a.no_rr, a.no_summary, a.address, a.serial),
                         ('recordings', 'bench', False, False, False, None, None))

    def test_validate_and_replay_synthetic_session(self):
        with tempfile.TemporaryDirectory() as root:
            path, _ = recording_tests.TestArchive().build(root)
            self.assertEqual(main(['validate', str(path)]), 0)
            out = path / 'cli_recomputed.csv'
            self.assertEqual(main(['replay', str(path), '--output', str(out)]), 0)
            self.assertTrue(out.exists())
            with self.assertRaises(FileExistsError):   # never overwrites
                main(['replay', str(path), '--output', str(out)])


class TestImportIsolation(unittest.TestCase):
    def test_offline_modules_do_not_import_hardware_or_gui(self):
        code = ('import sys, zephyr.protocol, zephyr.processing.metrics, zephyr.processing.baselines.v03, '
                'zephyr.recording, zephyr.replay, zephyr.streaming, zephyr.bluetooth_macos, zephyr.cli, zephyr.config; '
                'print(json.dumps(sorted(m for m in ("pylsl","IOBluetooth","Foundation","objc","matplotlib") if m in sys.modules)))')
        out = subprocess.run([sys.executable, '-c', 'import json; ' + code], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), [])


if __name__ == '__main__':
    unittest.main()
