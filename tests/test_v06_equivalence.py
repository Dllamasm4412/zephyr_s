"""Migration regression: the v0.7 package must give exactly the v0.6 results on identical inputs.

Compares against the frozen reference in reference/v0.6 (skipped if that folder is removed).
Exact equality (NaN == NaN) is required, not a tolerance: the algorithms were moved, not changed.
"""
import contextlib
import csv
import importlib
import json
import math
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from zephyr import protocol, streaming, recording, replay as replay_mod
from zephyr.processing import metrics, qrs, respiration
from zephyr.processing.baselines import v03
from tests.test_zephyr_qrs import synthetic
from tests.test_zephyr_recording import Node

REF = Path(__file__).parents[1] / 'reference' / 'v0.6'


def load_reference():
    sys.path.insert(0, str(REF))
    try:
        return types.SimpleNamespace(**{n: importlib.import_module(m) for n, m in [
            ('stream', 'stream_zephyr_metrics'), ('metrics', 'zephyr_metrics'), ('qrs', 'zephyr_qrs'),
            ('resp', 'zephyr_resp'), ('v03', 'zephyr_metrics_v03_baseline'),
            ('recording', 'zephyr_recording'), ('replay', 'replay_zephyr')]})
    finally:
        sys.path.remove(str(REF))


def same(a, b):
    """Exact structural equality with NaN == NaN."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple, np.ndarray)) or isinstance(b, (list, tuple, np.ndarray)):
        a, b = np.asarray(a, dtype=object), np.asarray(b, dtype=object)
        return a.shape == b.shape and all(same(x, y) for x, y in zip(a.ravel(), b.ravel()))
    a = a.item() if isinstance(a, np.generic) else a
    b = b.item() if isinstance(b, np.generic) else b
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return a == b


def ecg_signals():
    for mode in ('clean', 'inverted', 'variable', 'tall_t', 'noisy', 'ramp', 'missing', 'flat', 'noise', 'burst'):
        yield mode, synthetic(mode)[0]
    rng = np.random.default_rng(7)
    base = synthetic('clean')[0]
    for k in range(8):
        yield f'random{k}', base * rng.uniform(.3, 2) + rng.normal(0, rng.uniform(.005, .08), len(base))


def resp_signals():
    fs = respiration.RESP_RATE
    t = np.arange(math.ceil(45 * fs)) / fs
    rng = np.random.default_rng(11)
    yield 'short', 30 * np.sin(2 * np.pi * .2 * t[:200])
    yield 'zeros', np.zeros_like(t)
    for br in (6, 9, 12, 18, 24, 30):
        yield f'sine{br}', 30 * np.sin(2 * np.pi * br / 60 * t)
    yield 'harmonic', 30 * np.sin(2 * np.pi * .2 * t) + 30 * np.cos(4 * np.pi * .2 * t)
    yield 'mixed', 30 * np.sin(2 * np.pi * .2 * t) + 30 * np.sin(2 * np.pi * .37 * t)
    for k in range(10):
        yield f'random{k}', (rng.uniform(5, 40) * np.sin(2 * np.pi * rng.uniform(.1, .6) * t + rng.uniform(0, 6))
                             + rng.uniform(0, 25) * np.cos(4 * np.pi * rng.uniform(.1, .6) * t)
                             + rng.normal(0, rng.uniform(0, 10), len(t)))


def packet_stream(rng, specs, command):
    """Random valid packets of every type, plus ACK/NAK frames, garbage and corrupted CRCs."""
    out = bytearray()
    for i in range(400):
        r = rng.random()
        if r < .05:
            out += bytes(rng.integers(0, 256, rng.integers(1, 12)).tolist())
            continue
        if r < .10:
            frame = bytearray(command(int(rng.choice([0x16, 0x15, 0x19, 0xBD])), b'\x01'))
            frame[-1] = int(rng.choice([6, 0x15]))
            out += frame
            continue
        mid = int(rng.choice(list(specs)))
        payload = bytearray(rng.integers(0, 256, specs[mid][4]).tolist())
        payload[0] = i % 256
        if mid == 0x2B:
            payload[9] = int(rng.choice([2, 3, 3, 3, 4]))
        frame = bytearray(command(mid, bytes(payload)))
        if rng.random() < .05:
            frame[-2] ^= 0xFF
        out += frame
    return bytes(out)


def fragments(data, rng):
    i = 0
    while i < len(data):
        n = int(rng.integers(1, 200))
        yield data[i:i + n]
        i += n


PKG = Path(__file__).parents[1] / 'src' / 'zephyr'
# (package file, reference file, names that must be present and AST-identical in both)
MOVED = [
    ('processing/qrs.py', 'zephyr_qrs.py', ['QRSResult', '_empty', '_candidates', '_localize', 'detect_qrs']),
    ('processing/respiration.py', 'zephyr_resp.py',
     ['NAN', 'RESP_RATE', 'legacy_resp_metrics', 'agree', 'cycle_candidate', 'periodicity', 'spectrum', 'resp_metrics']),
    ('processing/metrics.py', 'zephyr_metrics.py',
     ['NAN', 'ECG_RATE', 'RESP_RATE', 'METRIC_FIELDS', 'ecg_peaks', 'valid_rr', 'ecg_metrics', 'Metrics']),
    ('processing/baselines/v03.py', 'zephyr_metrics_v03_baseline.py',
     ['ecg_peaks', 'valid_rr', 'ecg_metrics', 'resp_metrics', 'Metrics']),
    ('protocol.py', 'stream_zephyr_metrics.py',
     ['SPECS', 'SUMMARY_FIELDS', 'decode_summary', 'decode_samples', 'crc8', 'command', 'Parser', 'decode_waveform']),
    ('streaming.py', 'stream_zephyr_metrics.py', ['Publisher']),
    ('bluetooth_macos.py', 'stream_zephyr_metrics.py', ['run']),
    ('recording.py', 'zephyr_recording.py', ['utc_now', 'json_safe', 'SessionRecorder']),
    ('replay.py', 'replay_zephyr.py', ['replay']),
    ('dashboard.py', 'live_zephyr_metrics.py', ['WINDOW', 'main']),
]
# The only intended code edits in moved definitions (applied to the v0.6 source before comparing).
INTENDED_EDITS = [
    ("software_version='0.6'", 'software_version=__version__'),
    ('Start stream_zephyr_metrics.py first.', 'Start `zephyr stream` first.'),
]


def definitions(source):
    import ast
    out = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            out[node.name] = ast.dump(node)
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            out[node.targets[0].id] = ast.dump(node)
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Tuple):
            for i, t in enumerate(node.targets[0].elts):
                out[t.id] = ast.dump(node.value.elts[i])
    return out


@unittest.skipUnless(REF.is_dir(), 'reference/v0.6 not present')
class TestV06Equivalence(unittest.TestCase):
    def test_moved_code_is_ast_identical(self):
        """Strongest check: every moved function/class/constant is structurally identical to v0.6."""
        for new, old, names in MOVED:
            ref_source = (REF / old).read_text()
            for a, b in INTENDED_EDITS:
                ref_source = ref_source.replace(a, b)
            got, want = definitions((PKG / new).read_text()), definitions(ref_source)
            for name in names:
                with self.subTest(module=new, name=name):
                    self.assertIn(name, got)
                    self.assertEqual(got[name], want[name])

    @classmethod
    def setUpClass(cls):
        cls.ref = load_reference()

    def test_protocol(self):
        ref = self.ref.stream
        self.assertEqual(protocol.SPECS, ref.SPECS)
        self.assertEqual(protocol.SUMMARY_FIELDS, ref.SUMMARY_FIELDS)
        for seed in range(5):
            data = packet_stream(np.random.default_rng(seed), ref.SPECS, ref.command)
            self.assertEqual(protocol.command(0xBD, b'\x01\x00'), ref.command(0xBD, b'\x01\x00'))
            self.assertEqual(protocol.crc8(data[:500]), ref.crc8(data[:500]))
            new, old = protocol.Parser(), ref.Parser()
            a = [p for chunk in fragments(data, np.random.default_rng(seed)) for p in new.feed(chunk)]
            b = [p for chunk in fragments(data, np.random.default_rng(seed)) for p in old.feed(chunk)]
            self.assertEqual(a, b)
            self.assertEqual((new.errors, bytes(new.buffer)), (old.errors, bytes(old.buffer)))
            self.assertGreater(len(a), 300)
            for mid, payload, fin in a:
                if fin != 3:
                    continue
                try:
                    x = protocol.decode_samples(mid, payload)
                except ValueError as e:
                    with self.assertRaisesRegex(ValueError, str(e)):
                        ref.decode_samples(mid, payload)
                    continue
                self.assertTrue(same(x, ref.decode_samples(mid, payload)), (mid, payload.hex()))

    def test_qrs_and_ecg_metrics(self):
        for name, x in ecg_signals():
            with self.subTest(signal=name):
                a, b = qrs.detect_qrs(x), self.ref.qrs.detect_qrs(x)
                self.assertTrue(np.array_equal(a.peaks, b.peaks))
                self.assertTrue(same([a.agreement, a.accepted, a.reason, a.energy_count, a.amplitude_count],
                                     [b.agreement, b.accepted, b.reason, b.energy_count, b.amplitude_count]))
                da, db = {}, {}
                self.assertTrue(same(metrics.ecg_metrics(x, diagnostics=da), self.ref.metrics.ecg_metrics(x, diagnostics=db)))
                self.assertTrue(same(da, db))
                self.assertTrue(same(v03.ecg_metrics(x), self.ref.v03.ecg_metrics(x)))
                self.assertTrue(np.array_equal(v03.ecg_peaks(x), self.ref.v03.ecg_peaks(x)))

    def test_respiration(self):
        for name, x in resp_signals():
            with self.subTest(signal=name):
                da, db = {}, {}
                self.assertTrue(same(respiration.resp_metrics(x, diagnostics=da),
                                     self.ref.resp.resp_metrics(x, diagnostics=db)))
                self.assertTrue(same(da, db))
                la, lb = {}, {}
                self.assertTrue(same(respiration.legacy_resp_metrics(x, diagnostics=la),
                                     self.ref.resp.legacy_resp_metrics(x, diagnostics=lb)))
                self.assertTrue(same(la, lb))
                self.assertTrue(same(v03.resp_metrics(x), self.ref.v03.resp_metrics(x)))

    def _record(self, root, Publisher, SessionRecorder, schemas, timeline):
        r = SessionRecorder(root, 'eq', 'fake', 'fake', list(protocol.SPECS), schemas)
        fake = types.SimpleNamespace(StreamInfo=Node, StreamOutlet=Node, local_clock=lambda: 1000.0)
        with patch.dict(sys.modules, {'pylsl': fake}), contextlib.redirect_stdout(None):
            p = Publisher('fake', recorder=r)
            for data in timeline:
                p.publish_metrics() if data is None else p.feed(data)
        r.close('stopped', framing_crc_errors=p.parser.errors)
        return r.path, p

    def test_recording_and_replay(self):
        """Same packet timeline through v0.6 and v0.7 publisher+recorder: identical archives and replay."""
        rng = np.random.default_rng(3)
        timeline = []
        for i, chunk in enumerate(fragments(packet_stream(rng, protocol.SPECS, protocol.command), rng)):
            timeline.append(chunk)
            if i % 7 == 0:
                timeline.append(None)
        schemas = streaming.stream_schemas(list(protocol.SPECS))
        with tempfile.TemporaryDirectory() as root:
            pa, a = self._record(Path(root) / 'new', streaming.Publisher, recording.SessionRecorder, schemas, timeline)
            pb, b = self._record(Path(root) / 'old', self.ref.stream.Publisher, self.ref.recording.SessionRecorder, schemas, timeline)
            self.assertEqual(a.stats, b.stats)
            self.assertEqual((a.parser.errors, a.unsupported_summary), (b.parser.errors, b.unsupported_summary))
            self.assertEqual((pa / 'rx.bin').read_bytes(), (pb / 'rx.bin').read_bytes())
            strip = lambda e: {k: v for k, v in e.items() if k != 'elapsed_s'}
            ea = [strip(json.loads(l)) for l in (pa / 'events.jsonl').read_text().splitlines()]
            eb = [strip(json.loads(l)) for l in (pb / 'events.jsonl').read_text().splitlines()]
            self.assertEqual(ea, eb)
            for name in schemas:
                rows = lambda p: [{k: v for k, v in row.items() if k != 'host_elapsed_s'}
                                  for row in csv.DictReader((p / f'{name}.csv').open())]
                self.assertEqual(rows(pa), rows(pb), name)
            ma, mb = (json.loads((p / 'manifest.json').read_text()) for p in (pa, pb))
            volatile = {'started_utc', 'ended_utc', 'elapsed_s', 'software_version'}
            self.assertEqual({k: v for k, v in ma.items() if k not in volatile},
                             {k: v for k, v in mb.items() if k not in volatile})
            self.assertEqual((ma['software_version'], mb['software_version']), ('0.7.0', '0.6'))
            # v0.7 replay must verify both archives, and agree with v0.6 replay.
            for p in (pa, pb):
                self.assertTrue(same(replay_mod.replay(p), self.ref.replay.replay(p)))


if __name__ == '__main__':
    unittest.main()
