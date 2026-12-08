import unittest
import numpy as np
from zephyr.processing.respiration import legacy_resp_metrics as resp_metrics, RESP_RATE
from zephyr.processing.baselines.v03 import resp_metrics as baseline

class TestRespDiagnostics(unittest.TestCase):
    def test_clean_and_warmup(self):
        t = np.arange(round(45*RESP_RATE))/RESP_RATE
        x = 30*np.sin(2*np.pi*.2*t)
        d = {}
        self.assertAlmostEqual(resp_metrics(x, diagnostics=d), 12, delta=.2)
        self.assertEqual(d['reason'], 'ok')
        self.assertTrue(np.isnan(resp_metrics(x[:100], diagnostics=d)))
        self.assertIn('warming up', d['reason'])
    def test_unchanged_estimates(self):
        t = np.arange(round(45*RESP_RATE))/RESP_RATE
        for x in [np.zeros_like(t), 30*np.sin(2*np.pi*.2*t), 30*np.sin(2*np.pi*.17*t)+20*np.sin(2*np.pi*.31*t), 30*np.sin(2*np.pi*.08*t)]:
            d = {}
            a, b = resp_metrics(x, diagnostics=d), baseline(x)
            self.assertTrue((np.isnan(a) and np.isnan(b)) or a == b)
            self.assertEqual(d['reason'] == 'ok', np.isfinite(a))
