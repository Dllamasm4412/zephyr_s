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


from zephyr_qrs import detect_qrs


def ecg_peaks(x, fs=ECG_RATE):
    result = detect_qrs(x, fs)
    return result.peaks if result.accepted else np.array([], dtype=int)


def valid_rr(rr):
    rr = np.asarray(rr, dtype=float)
    if len(rr) < 3 or np.any((rr < .30) | (rr > 2.0)):
        return False
    # Conservative screening: reject, rather than delete or interpolate, suspect intervals.
    median = np.median(rr)
    return bool(np.all(np.abs(rr-median) <= .35*median))


def ecg_metrics(x, fs=ECG_RATE, diagnostics=None):
    x = np.asarray(x, dtype=float)
    hr = rmssd = sdnn = NAN
    count = 0
    if len(x) >= round(12*fs):
        result = detect_qrs(x[-round(12*fs):], fs)
        rr = np.diff(result.peaks)/fs
        recent = rr[-5:]
        if diagnostics is not None:
            diagnostics.update(agreement=result.agreement, reason=result.reason)
        if result.accepted and valid_rr(recent) and np.all((rr >= .30) & (rr <= 2.0)):
            hr = 60/np.median(recent)
        elif diagnostics is not None and result.accepted:
            diagnostics["reason"] = "suspect RR intervals"
    if len(x) >= round(60*fs):
        result = detect_qrs(x[-round(60*fs):], fs)
        rr = np.diff(result.peaks)/fs
        count = len(rr)
        if result.accepted and len(rr) >= 20 and valid_rr(rr):
            rmssd = 1000*np.sqrt(np.mean(np.diff(rr)**2))
            sdnn = 1000*np.std(rr, ddof=1)
    return hr, rmssd, sdnn, count


from zephyr_resp import resp_metrics


class Metrics:
    def __init__(self):
        self.qrs_diagnostics = {}
        self.resp_diagnostics = {}
        self.resp_coverage = dict(updates=0, eligible=0, legacy=0, current=0, recovered=0, lost=0)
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
        self.qrs_diagnostics = dict(agreement=NAN, reason="warming up / no continuous ECG")
        hr, rmssd, sdnn, count = ecg_metrics(self.ecg, diagnostics=self.qrs_diagnostics)
        self.resp_diagnostics = {}
        br = resp_metrics(self.resp, diagnostics=self.resp_diagnostics)
        c = self.resp_coverage
        c['updates'] += 1
        if len(self.resp) >= math.ceil(30*RESP_RATE):
            c['eligible'] += 1
            old_ok = math.isfinite(self.resp_diagnostics['legacy_rate'])
            new_ok = math.isfinite(br)
            c['legacy'] += int(old_ok)
            c['current'] += int(new_ok)
            c['recovered'] += int(new_ok and not old_ok)
            c['lost'] += int(old_ok and not new_ok)
        return [hr, br, rmssd, sdnn, len(self.ecg)/ECG_RATE,
                len(self.resp)/RESP_RATE, count]
