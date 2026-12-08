"""Adaptive two-view QRS detector for clean/moderately noisy single-lead ECG.
Not a clinical detector; windowed zero-phase processing, not causal beat detection.
"""
from dataclasses import dataclass
import numpy as np
from scipy.signal import butter, sosfiltfilt, find_peaks
from scipy.ndimage import uniform_filter1d

@dataclass
class QRSResult:
    peaks: np.ndarray
    agreement: float
    accepted: bool
    reason: str
    energy_count: int = 0
    amplitude_count: int = 0


def _empty(reason):
    return QRSResult(np.array([], dtype=int), np.nan, False, reason)


def _candidates(feature, fs, absolute_floor, fraction):
    # Local thresholds follow changes in QRS magnitude; 2 s blocks overlap by context.
    # A short refractory period on the feature prevents repeated detections of one QRS.
    peaks, _ = find_peaks(feature, distance=max(1, round(.20*fs)))
    accepted = []
    step = round(2*fs)
    for start in range(0, len(feature), step):
        stop = min(start+step, len(feature))
        local = feature[max(0,start-step):min(len(feature),stop+step)]
        med = np.median(local)
        mad = np.median(np.abs(local-med))
        high = np.percentile(local, 98)
        threshold = max(absolute_floor, med+5*1.4826*mad, med+fraction*(high-med))
        p = peaks[(peaks>=start)&(peaks<stop)]
        accepted.extend(p[feature[p]>=threshold])
    return np.asarray(accepted,dtype=int)


def _localize(candidates, narrow, broad, fs):
    # Anchor on the strongest QRS excursion, then refine on broader ECG to preserve timing.
    anchors = []
    for p in candidates:
        lo,hi=max(0,p-round(.09*fs)),min(len(narrow),p+round(.09*fs)+1)
        a=lo+np.argmax(np.abs(narrow[lo:hi]))
        sign=1 if narrow[a]>=0 else -1
        lo,hi=max(0,a-round(.035*fs)),min(len(broad),a+round(.035*fs)+1)
        k=lo+np.argmax(sign*broad[lo:hi])
        if round(.5*fs)<=k<len(narrow)-round(.5*fs):
            anchors.append(int(k))
    # Retain the strongest candidate if two anchors land within 250 ms.
    unique=[]
    for p in sorted(set(anchors)):
        if unique and p-unique[-1]<round(.25*fs):
            if abs(narrow[p])>abs(narrow[unique[-1]]): unique[-1]=p
        else: unique.append(p)
    return np.asarray(unique,dtype=int)


def detect_qrs(x, fs=250.):
    x=np.asarray(x,dtype=float)
    if x.ndim!=1 or len(x)<round(3*fs) or not np.isfinite(x).all():
        return _empty('insufficient or invalid samples')
    if np.ptp(x)<.075:
        return _empty('flat signal')
    if np.mean(np.abs(x)>=12.5)>.005:
        return _empty('possible clipping')
    narrow=sosfiltfilt(butter(2,[5,20],btype='bandpass',fs=fs,output='sos'),x)
    broad=sosfiltfilt(butter(2,[.7,40],btype='bandpass',fs=fs,output='sos'),x)
    # View 1: slope energy in an 80 ms centered moving window (Pan-Tompkins inspired).
    derivative=np.gradient(narrow)*fs
    energy=uniform_filter1d(derivative**2,size=max(1,round(.08*fs)),mode='nearest')
    a=_localize(_candidates(energy,fs,1.0,.13),narrow,broad,fs)
    # View 2: polarity-independent QRS amplitude, separately thresholded.
    b=_localize(_candidates(np.abs(narrow),fs,.025,.28),narrow,broad,fs)
    # One-to-one match. Unmatched detections are NOT silently deleted to produce HRV.
    i=j=0; matched=[]; tolerance=round(.075*fs)
    while i<len(a) and j<len(b):
        d=int(a[i])-int(b[j])
        if abs(d)<=tolerance:
            matched.append(int(a[i])); i+=1; j+=1
        elif d<0: i+=1
        else: j+=1
    n=len(matched); agreement=2*n/(len(a)+len(b)) if len(a)+len(b) else 0.
    peaks=np.asarray(matched,dtype=int)
    reason='ok'
    if n<4: reason='too few matched beats'
    elif agreement<.90: reason='detector disagreement'
    # Disagreement within the matched span can hide an extra/missed beat; refuse window.
    elif any(not np.any(np.abs(peaks-p)<=tolerance) for p in np.r_[a,b] if peaks[0]<=p<=peaks[-1]):
        reason='unmatched interior beat'
    elif peaks[0]>round(2.5*fs) or len(x)-1-peaks[-1]>round(2.5*fs):
        reason='incomplete beat coverage'
    else:
        # Reject low contrast and high broadband residuals; heuristic, not calibrated SQI.
        qrs=np.median(np.abs(narrow[peaks]))
        residual=x-broad
        # Baseline is removed from the residual by differencing to focus on HF noise.
        noise=1.4826*np.median(np.abs(np.diff(residual)-np.median(np.diff(residual))))
        if qrs<.035 or noise>max(.04,.35*qrs): reason='poor signal contrast'
    return QRSResult(peaks,agreement,reason=='ok',reason,len(a),len(b))
