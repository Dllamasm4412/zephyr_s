"""Respiration rate consensus, exploratory v0.5. Rates are window estimates, not breath events."""
import math
import numpy as np
from scipy.signal import butter, sosfiltfilt, find_peaks, periodogram

NAN = float('nan')
RESP_RATE = 1000.0 / 56
LOW, HIGH = .08, .7

def legacy_resp_metrics(x, fs=RESP_RATE, diagnostics=None):
    """Same v0.4 estimator; optionally report exact rejection reason."""
    x = np.asarray(x, dtype=float)
    d = diagnostics if diagnostics is not None else {}
    d.update(reason='ok', seconds=len(x)/fs, periods=[], peaks=0)
    def reject(reason):
        d['reason'] = reason
        return NAN
    if len(x) < math.ceil(30*fs):
        return reject('warming up / discontinuous data')
    if not np.all(np.isfinite(x)):
        return reject('nonfinite samples')
    if np.ptp(x) < 4:
        return reject('raw amplitude too low')
    y = sosfiltfilt(butter(2, [.08, .7], btype='bandpass', fs=fs, output='sos'), x)
    span = np.percentile(y, 95)-np.percentile(y, 5)
    d['filtered_span'] = float(span)
    if span < 2:
        return reject('filtered amplitude too low')
    peaks, _ = find_peaks(y, distance=round(fs/.7), prominence=max(1, .25*span))
    peaks = peaks[(peaks >= round(2*fs)) & (peaks < len(x)-round(2*fs))]
    periods = np.diff(peaks)/fs
    d.update(peaks=len(peaks), periods=periods.tolist())
    if len(periods) < 3:
        return reject('fewer than 3 complete peak intervals')
    if np.any((periods < 1/.7) | (periods > 1/.08)):
        return reject('breath interval outside 1.43-12.5 s')
    if np.any(np.abs(periods-np.median(periods)) > .4*np.median(periods)):
        return reject('breath interval differs >40% from median')
    return 60/np.median(periods)



def agree(a, b):
    return bool(np.isfinite(a) and np.isfinite(b) and
                abs(a-b) <= max(1.5, .15*min(a,b)))


def cycle_candidate(y, fs, span, polarity):
    peaks, _ = find_peaks(polarity*y, distance=round(fs/HIGH),
                          prominence=max(1., .25*span))
    peaks = peaks[(peaks >= round(2*fs)) & (peaks < len(y)-round(2*fs))]
    periods = np.diff(peaks)/fs
    if len(periods) < 3:
        return NAN, periods, 0
    valid = periods[(periods >= 1/HIGH) & (periods <= 1/LOW)]
    if len(valid) < 3:
        return NAN, periods, 0
    med = np.median(valid)
    inliers = valid[np.abs(valid-med) <= .25*med]
    if len(inliers) < 3 or len(inliers)/len(periods) < .60:
        return NAN, periods, len(inliers)
    return float(60/np.median(inliers)), periods, len(inliers)


def periodicity(y, fs):
    """Normalized overlapping-lag correlation; prefer first strong local maximum."""
    lmin, lmax = math.ceil(fs/HIGH), min(math.floor(fs/LOW), len(y)//2)
    lags = np.arange(lmin, lmax+1)
    ac = []
    for lag in lags:
        a, b = y[:-lag], y[lag:]
        a, b = a-a.mean(), b-b.mean()
        norm = np.linalg.norm(a)*np.linalg.norm(b)
        ac.append(float(np.dot(a,b)/norm) if norm else 0.)
    ac = np.asarray(ac)
    peaks, _ = find_peaks(ac)
    if not len(peaks):
        return NAN, 0.
    strong = peaks[ac[peaks] >= max(.55, .85*np.max(ac[peaks]))]
    if not len(strong):
        return NAN, float(np.max(ac[peaks]))
    k = strong[0]
    return float(60*fs/lags[k]), float(ac[k])


def spectrum(y, fs):
    """Hann periodogram; zero padding interpolates, not adds resolution."""
    n = len(y)
    f, p = periodogram(y, fs=fs, window='hann', detrend='constant',
                       nfft=8*2**math.ceil(math.log2(n)))
    band = (f >= LOW) & (f <= HIGH)
    if not np.any(band) or p[band].sum() <= 0:
        return NAN, 0.
    k = np.argmax(np.where(band,p,-1))
    width = max(1.5/60, 1.5*fs/n)
    concentration = float(p[band & (np.abs(f-f[k]) <= width)].sum()/p[band].sum())
    if concentration < .55:
        return NAN, concentration
    return float(60*f[k]), concentration


def resp_metrics(x, fs=RESP_RATE, diagnostics=None):
    """Preserve the legacy estimate when corroborated; otherwise use consensus.

    Require continuous finite data and at least one cycle view corroborated by
    periodic evidence. Recovery requires both autocorrelation and spectral support.
    Never substitute the device rate or a stale previous value.
    """
    d = diagnostics if diagnostics is not None else {}
    x = np.asarray(x, dtype=float)
    old = {}
    baseline = legacy_resp_metrics(x, fs, old)
    d.clear(); d.update(old)
    d.update(legacy_reason=old['reason'], legacy_rate=baseline, peak_rate=NAN,
             trough_rate=NAN, acf_rate=NAN, spectral_rate=NAN,
             acf_strength=0., spectral_concentration=0., method='none')
    def reject(reason):
        d['reason'] = reason
        return NAN
    if len(x) < math.ceil(30*fs) or not np.all(np.isfinite(x)) or np.ptp(x)<4:
        return reject(old['reason'])
    y = sosfiltfilt(butter(2,[LOW,HIGH],btype='bandpass',fs=fs,output='sos'), x)
    span = float(np.percentile(y,95)-np.percentile(y,5))
    if span < 2:
        return reject('filtered amplitude too low')
    # Reject near-flat segments (e.g. loose strap or prolonged pauses) rather than
    # extrapolating a global period. Use raw signal to avoid filter ringing.
    block = round(8*fs)
    for i in sorted(set(range(0, len(x)-block+1, max(1,block//2))) | {len(x)-block}):
        if np.ptp(x[i:i+block]) < max(2.,.08*span):
            return reject('near-flat segment in respiration window')
    pr, pp, pn = cycle_candidate(y,fs,span,1)
    tr, tp, tn = cycle_candidate(y,fs,span,-1)
    ar, strength = periodicity(y,fs)
    sr, concentration = spectrum(y,fs)
    d.update(peak_rate=pr,trough_rate=tr,acf_rate=ar,spectral_rate=sr,
             acf_strength=strength,spectral_concentration=concentration,
             peak_inliers=pn,trough_inliers=tn,trough_periods=tp.tolist())
    if np.isfinite(baseline) and (agree(baseline,ar) or agree(baseline,sr)):
        # Do not keep baseline if the other periodic view strongly contradicts it.
        if all(not np.isfinite(v) or agree(baseline,v) for v in (ar,sr)):
            d.update(reason='ok',method='legacy corroborated')
            return baseline
    if not agree(ar,sr):
        return reject('periodic methods weak or disagree')
    candidates = [v for v in (pr,tr) if agree(v,ar) and agree(v,sr)]
    if not candidates:
        return reject('no respiratory cycle support for periodic estimates')
    d.update(reason='ok', method='consensus recovery')
    return float(np.median(candidates))
