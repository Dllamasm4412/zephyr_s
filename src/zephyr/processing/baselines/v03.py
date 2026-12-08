"""Exploratory waveform metrics. No clinical or research accuracy validation."""
import math
from collections import deque
import numpy as np
from scipy.signal import butter, sosfiltfilt, find_peaks

NAN = float('nan')
ECG_RATE = 250.0
RESP_RATE = 1000.0 / 56
METRIC_FIELDS = [('ecg_hr', 'bpm'), ('waveform_resp_rate', 'breaths/min'),
                 ('ecg_rmssd_60s', 'ms'), ('ecg_sdnn_60s', 'ms'),
                 ('ecg_contiguous_seconds', 's'), ('resp_contiguous_seconds', 's'),
                 ('ecg_rr_count_60s', 'count')]


def ecg_peaks(x, fs=ECG_RATE):
    x = np.asarray(x, dtype=float)
    if len(x) < 3*fs or not np.all(np.isfinite(x)) or np.ptp(x) < .075:
        return np.array([], dtype=int)
    filtered = sosfiltfilt(butter(2, [5, 20], btype='bandpass', fs=fs, output='sos'), x)
    # Positive R peaks observed on this strap; no automatic polarity switching.
    threshold = max(.025, .25*np.percentile(np.abs(filtered), 98))
    peaks, _ = find_peaks(filtered, distance=int(.30*fs), prominence=threshold)
    # Exclude edge transients of the zero-phase filter.
    return peaks[(peaks >= int(.4*fs)) & (peaks < len(x)-int(.4*fs))]


def valid_rr(rr):
    rr = np.asarray(rr, dtype=float)
    if len(rr) < 3 or np.any((rr < .30) | (rr > 2.0)):
        return False
    # Conservative screening: reject, rather than delete or interpolate, suspect intervals.
    median = np.median(rr)
    return bool(np.all(np.abs(rr-median) <= .35*median))


def ecg_metrics(x, fs=ECG_RATE):
    x = np.asarray(x, dtype=float)
    hr = rmssd = sdnn = NAN
    count = 0
    if len(x) >= round(12*fs):
        p = ecg_peaks(x[-round(12*fs):], fs)
        rr = np.diff(p)/fs
        if valid_rr(rr):
            hr = 60/np.median(rr)
    if len(x) >= round(60*fs):
        p = ecg_peaks(x[-round(60*fs):], fs)
        rr = np.diff(p)/fs
        count = len(rr)
        if len(rr) >= 20 and valid_rr(rr):
            rmssd = 1000*np.sqrt(np.mean(np.diff(rr)**2))
            sdnn = 1000*np.std(rr, ddof=1)
    return hr, rmssd, sdnn, count


def resp_metrics(x, fs=RESP_RATE):
    x = np.asarray(x, dtype=float)
    if len(x) < math.ceil(30*fs) or not np.all(np.isfinite(x)) or np.ptp(x) < 4:
        return NAN
    y = sosfiltfilt(butter(2, [.08, .7], btype='bandpass', fs=fs, output='sos'), x)
    span = np.percentile(y, 95)-np.percentile(y, 5)
    if span < 2:
        return NAN
    peaks, _ = find_peaks(y, distance=round(fs/.7), prominence=max(1, .25*span))
    peaks = peaks[(peaks >= round(2*fs)) & (peaks < len(x)-round(2*fs))]
    periods = np.diff(peaks)/fs
    if len(periods) < 3 or np.any((periods < 1/.7) | (periods > 1/.08)):
        return NAN
    if np.any(np.abs(periods-np.median(periods)) > .4*np.median(periods)):
        return NAN
    return 60/np.median(periods)


class Metrics:
    def __init__(self):
        self.ecg = deque(maxlen=round(60*ECG_RATE))
        self.resp = deque(maxlen=math.ceil(45*RESP_RATE))

    def feed(self, msgid, values, gap=False):
        buffer = {0x22:self.ecg, 0x21:self.resp}.get(msgid)
        if buffer is None:
            return
        if gap:
            buffer.clear()
        for sample in values:
            v = sample[0]
            if not math.isfinite(v):
                buffer.clear()
            else:
                buffer.append(v)

    def calculate(self, ecg_fresh=True, resp_fresh=True):
        if not ecg_fresh:
            self.ecg.clear()
        if not resp_fresh:
            self.resp.clear()
        hr, rmssd, sdnn, count = ecg_metrics(self.ecg)
        br = resp_metrics(self.resp)
        return [hr, br, rmssd, sdnn, len(self.ecg)/ECG_RATE,
                len(self.resp)/RESP_RATE, count]
