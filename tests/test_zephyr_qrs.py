"""Deterministic synthetic comparison; not an annotated clinical benchmark."""
import unittest
import numpy as np
from zephyr.processing.qrs import detect_qrs
from zephyr.processing.metrics import ecg_metrics
from zephyr.processing.baselines.v03 import ecg_metrics as old_metrics, ecg_peaks as old_peaks
FS=250

def synthetic(mode='clean'):
    t=np.arange(60*FS)/FS
    beats=np.arange(.6,60,.8)
    if mode=='ramp':
        beats=np.cumsum(np.r_[.6,np.linspace(1.05,.6,75)])
        beats=beats[beats<60]
    rng=np.random.default_rng(41)
    x=np.zeros_like(t)
    for j,b in enumerate(beats):
        if mode=='missing' and j==70: continue
        amp=.45+.65*(.5+.5*np.sin(b*.5)) if mode=='variable' else 1
        x+=amp*(np.exp(-.5*((t-b)/.014)**2)-.15*np.exp(-.5*((t-b+.03)/.01)**2)-.2*np.exp(-.5*((t-b-.03)/.01)**2))
        x+=(.9 if mode=='tall_t' else .25)*np.exp(-.5*((t-b-.24)/.065)**2)
    x+=.25*np.sin(2*np.pi*.23*t)
    if mode=='inverted': x=-x
    if mode=='noisy': x+=rng.normal(0,.025,len(t))+.03*np.sin(2*np.pi*60*t)
    if mode=='flat': x[:]=0
    if mode=='noise': x=rng.normal(0,.2,len(t))
    if mode=='burst': x[-500:]+=rng.normal(0,1,500)
    return x,beats

class TestQRS(unittest.TestCase):
    def test_clean_and_moderate_distortions(self):
        for mode in ('clean','inverted','variable','tall_t','noisy'):
            with self.subTest(mode=mode):
                x,beats=synthetic(mode)
                ref=beats[(beats>=.5)&(beats<59.5)]
                result=detect_qrs(x)
                self.assertTrue(result.accepted,result.reason)
                self.assertEqual(len(result.peaks),len(ref))
                self.assertLessEqual(np.max(np.abs(result.peaks/FS-ref)),.012)
                self.assertAlmostEqual(ecg_metrics(x)[0],75,delta=1)
    def test_inverted_timing_comparison(self):
        x,beats=synthetic('inverted'); ref=beats[(beats>=.5)&(beats<59.5)]
        old=np.mean(abs(old_peaks(x)/FS-ref))*1000
        new=np.mean(abs(detect_qrs(x).peaks/FS-ref))*1000
        print(f'Inverted synthetic peak MAE: v0.3 {old:.1f} ms; v0.4 {new:.1f} ms')
        self.assertLess(new,old)
    def test_ramp_tracking(self):
        x,beats=synthetic('ramp'); ref=beats[beats<59.5]; target=60/np.median(np.diff(ref)[-5:])
        old,new=old_metrics(x)[0],ecg_metrics(x)[0]
        print(f'Ramp recent target {target:.2f} bpm; v0.3 {old:.2f}; v0.4 {new:.2f}')
        self.assertLess(abs(new-target),abs(old-target))
        self.assertAlmostEqual(new,target,delta=1)
    def test_rejection(self):
        for mode in ('flat','noise','burst','missing'):
            with self.subTest(mode=mode):
                x,_=synthetic(mode)
                hr,rmssd,sdnn,_=ecg_metrics(x)
                self.assertTrue(np.isnan([hr,rmssd,sdnn]).all())
    def test_nan_and_clipping(self):
        x,_=synthetic(); x[0]=np.nan
        self.assertFalse(detect_qrs(x).accepted)
        x[:200]=12.7
        self.assertEqual(detect_qrs(x).reason,'possible clipping')

if __name__=='__main__': unittest.main()
