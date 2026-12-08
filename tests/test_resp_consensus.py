import math
import unittest
import numpy as np
from zephyr.processing.respiration import resp_metrics, legacy_resp_metrics, RESP_RATE
from zephyr.processing.metrics import Metrics

FS = RESP_RATE

class TestRespConsensus(unittest.TestCase):
    def test_clean_rates(self):
        t = np.arange(math.ceil(45*FS))/FS
        for br in (6, 9, 12, 18, 24, 30):
            x = 30*np.sin(2*np.pi*br/60*t)
            d = {}
            self.assertAlmostEqual(resp_metrics(x, diagnostics=d), br, delta=.6)
            self.assertEqual(d['reason'], 'ok')

    def test_double_peak_rolling_coverage(self):
        t = np.arange(round(180*FS))/FS
        x = 30*np.sin(2*np.pi*.2*t)+24*np.cos(4*np.pi*.2*t+.2*np.sin(t*.15))
        w = math.ceil(45*FS)
        before, after = [], []
        for end in range(w,len(t),round(FS)):
            d = {}
            after.append(resp_metrics(x[end-w:end], diagnostics=d))
            before.append(d['legacy_rate'])
        before, after = np.asarray(before), np.asarray(after)
        b, a = np.isfinite(before), np.isfinite(after)
        self.assertGreater(a.sum(), b.sum())
        self.assertGreater(a.sum()/len(a), .50)
        self.assertLess(np.max(np.abs(after[a]-12)), .5)
        print(f'Double-peak fixture: baseline {b.sum()}/{len(b)}; consensus {a.sum()}/{len(a)}; accepted MAE {np.mean(np.abs(after[a]-12)):.3f} rpm')

    def test_rejections(self):
        t = np.arange(math.ceil(45*FS))/FS
        x = 30*np.sin(2*np.pi*.2*t)
        flat = x.copy(); flat[-round(10*FS):] = 0
        bad = x.copy(); bad[150] = np.nan
        noise = np.random.default_rng(1).normal(0,20,len(t))
        mixed = x + 30*np.sin(2*np.pi*.37*t)
        for signal in (x[:200], np.zeros_like(t), bad, flat, noise, mixed):
            self.assertTrue(np.isnan(resp_metrics(signal)))

    def test_harmonic_ambiguity(self):
        t = np.arange(math.ceil(45*FS))/FS
        x = 30*np.sin(2*np.pi*.2*t)+30*np.cos(4*np.pi*.2*t)
        self.assertTrue(np.isnan(resp_metrics(x)))

    def test_buffer_reset_and_coverage(self):
        t = np.arange(math.ceil(45*FS))/FS
        x = 30*np.sin(2*np.pi*.2*t)
        m = Metrics()
        m.feed(0x21, [[v] for v in x])
        self.assertAlmostEqual(m.calculate()[1],12,delta=.2)
        self.assertEqual(m.resp_coverage['current'],1)
        m.feed(0x21, [[1.]]*18, gap=True)
        self.assertTrue(np.isnan(m.calculate()[1]))
        self.assertEqual(m.resp_coverage['eligible'],1)
        self.assertEqual(m.resp_coverage['updates'],2)
        self.assertTrue(np.isnan(m.calculate(resp_fresh=False)[1]))

if __name__ == '__main__':
    unittest.main()
