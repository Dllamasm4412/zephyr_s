"""LSL stream definitions are part of the public interface; pin them. Fake pylsl, no network."""
import sys
import types
import unittest
from unittest.mock import patch

from zephyr.streaming import Publisher
from zephyr.processing.metrics import METRIC_FIELDS


class FakeInfo:
    created = []

    def __init__(self, name, kind, count, rate, fmt, source_id):
        self.args = dict(name=name, kind=kind, count=count, rate=rate, fmt=fmt, source_id=source_id)
        self.channels = []
        self.values = {}
        FakeInfo.created.append(self)

    def desc(self):
        return self

    def append_child(self, name):
        if name == 'channel':
            self.channels.append({})
        return self

    def append_child_value(self, key, value):
        if self.channels and key in ('label', 'type', 'unit'):
            self.channels[-1][key] = value
        else:
            self.values[key] = value
        return self


class FakeOutlet:
    def __init__(self, info):
        self.info = info


EXPECTED = {
    # name: (type, nominal rate, [(label, unit), ...], source-id suffix)
    'ZephyrECG': ('ECG', 250.0, [('ECG1', 'millivolts')], 'ECG'),
    'ZephyrResp': ('Respiration', 1000.0 / 56, [('Respiration', 'unnormalized')], 'Resp'),
    'ZephyrRtoR': ('Misc', 1000.0 / 56, [('RtoR', 'milliseconds')], 'RtoR'),
    'ZephyrSummary': ('Misc', 1.0, [
        ('heart_rate', 'bpm'), ('respiration_rate', 'breaths/min'), ('device_hrv', 'ms'),
        ('heart_rate_confidence', 'percent'), ('breathing_rate_confidence', 'percent'),
        ('heart_rate_unreliable', 'binary'), ('respiration_rate_unreliable', 'binary'),
        ('hrv_unreliable', 'binary'), ('summary_version', 'version'), ('status_word', 'bitmask')], 'Summary'),
    'ZephyrDerived': ('Metrics', 0, list(METRIC_FIELDS), 'Derived'),
}


class TestStreamDefinitions(unittest.TestCase):
    def test_outlets(self):
        FakeInfo.created = []
        fake = types.SimpleNamespace(StreamInfo=FakeInfo, StreamOutlet=FakeOutlet, local_clock=lambda: 0.0)
        with patch.dict(sys.modules, {'pylsl': fake}):
            Publisher('BHT000000')
        infos = {i.args['name']: i for i in FakeInfo.created}
        self.assertEqual(set(infos), set(EXPECTED))
        for name, (kind, rate, fields, suffix) in EXPECTED.items():
            with self.subTest(stream=name):
                i = infos[name]
                self.assertEqual(i.args['kind'], kind)
                self.assertAlmostEqual(i.args['rate'], rate, places=9)
                self.assertEqual(i.args['count'], len(fields))
                self.assertEqual(i.args['fmt'], 'float32')
                self.assertEqual(i.args['source_id'], 'BHT000000-' + suffix)
                self.assertEqual([(c['label'], c['unit']) for c in i.channels], fields)
                self.assertEqual(i.values['timestamp_method'],
                                 'host_packet_arrival_approximate' if rate else 'host_estimate_publish_time')
        self.assertEqual([f[0] for f in METRIC_FIELDS],
                         ['ecg_hr', 'waveform_resp_rate', 'ecg_rmssd_60s', 'ecg_sdnn_60s',
                          'ecg_contiguous_seconds', 'resp_contiguous_seconds', 'ecg_rr_count_60s'])

    def test_optional_streams_disabled(self):
        FakeInfo.created = []
        fake = types.SimpleNamespace(StreamInfo=FakeInfo, StreamOutlet=FakeOutlet, local_clock=lambda: 0.0)
        with patch.dict(sys.modules, {'pylsl': fake}):
            Publisher('x', active=[0x22, 0x21])
        self.assertEqual([i.args['name'] for i in FakeInfo.created], ['ZephyrECG', 'ZephyrResp', 'ZephyrDerived'])


if __name__ == '__main__':
    unittest.main()
