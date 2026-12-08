"""Zephyr raw waveform and metric dashboard; timestamps approximate."""
from collections import deque
import time
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from pylsl import StreamInlet, resolve_byprop, local_clock

WINDOW = 20.0


def main():
    plt.style.use('dark_background')
    fig, axes = plt.subplots(3, 1, figsize=(13, 9), sharex=True)
    fig.patch.set_facecolor('#101418')
    fig.suptitle('ZEPHYR | PHYSIOLOGICAL MONITOR', fontsize=17, y=.98)
    metric_text = fig.text(.08, .925, 'Waiting for metrics...', fontsize=11, color='#40e0a0')
    device_text = fig.text(.08, .89, 'Waiting for device summary...', fontsize=11, color='#65b8ff')
    metric_inlets = {}
    latest = {}
    panels = []
    try:
        for ax, name, title, unit, color in zip(
            axes, ['ZephyrECG', 'ZephyrResp', 'ZephyrRtoR'], ['ECG (raw)', 'Respiration (raw)', 'Native R-R (magnitude, held between beats)'],
            ['Amplitude (mV)', 'Chest expansion (a.u.)', 'Interval (ms)'], ['#40e0a0', '#65b8ff', '#b59aef']
        ):
            print(f'Searching for {name}...', flush=True)
            streams = resolve_byprop('name', name, timeout=2 if name == 'ZephyrRtoR' else 10)
            if not streams:
                if name == 'ZephyrRtoR':
                    ax.set_title('Native R-R unavailable; restart viewer if enabled', loc='left')
                    ax.set_xlim(-WINDOW, 0)
                    continue
                raise RuntimeError(f'{name} not found. Start stream_zephyr_metrics.py first.')
            if len(streams) != 1:
                raise RuntimeError(f'Multiple {name} outlets found. Stop duplicate publishers.')
            rate = streams[0].nominal_srate()
            inlet = StreamInlet(streams[0], max_buflen=30)
            panel = dict(ax=ax, inlet=inlet, rate=rate, name=name, color=color,
                         stamps=deque(), values=deque(), count=0, last=None)
            panels.append(panel)
            inlet.open_stream(timeout=5)
            ax.set_facecolor('#101418')
            ax.set_title(title, loc='left')
            ax.set_ylabel(unit)
            ax.set_xlim(-WINDOW, 0)
            ax.set_ylim(-1, 1)
            ax.grid(True, color='#344047', alpha=0.6)
            panel['line'], = ax.plot([], [], color=color, linewidth=1.2)
            panel['status'] = ax.text(.02, .95, 'WAITING', transform=ax.transAxes,
                                      va='top', color=color, fontsize=10)
            print(f'Connected: {name} ({rate:.3f} Hz)', flush=True)
        axes[-1].set_xlabel('Seconds relative to now (approximate host time)')
        for name, expected in [('ZephyrDerived', 7), ('ZephyrSummary', 10)]:
            streams = resolve_byprop('name', name, timeout=3)
            if len(streams) > 1:
                raise RuntimeError(f'Multiple {name} outlets found.')
            if streams:
                if streams[0].channel_count() != expected:
                    raise RuntimeError(f'Unexpected {name} schema; use the matching publisher.')
                inlet = StreamInlet(streams[0], max_buflen=30)
                metric_inlets[name] = inlet
                inlet.open_stream(timeout=5)
        fig.tight_layout(rect=(0, 0, 1, .85))

        def fmt(v, digits=1):
            return f'{v:.{digits}f}' if np.isfinite(v) else '--'

        def metric_value(name):
            item = latest.get(name)
            if item is not None and time.monotonic()-item[1] < 3:
                return item[0]
            return None

        def update(_):
            now = local_clock()
            for p in panels:
                samples, stamps = p['inlet'].pull_chunk(timeout=0, max_samples=8192)
                if samples:
                    p['stamps'].extend(stamps)
                    values = np.asarray(samples)[:, 0]
                    if p['name'] == 'ZephyrRtoR':
                        values = np.abs(values)
                        values[(values < 300) | (values > 2000)] = np.nan
                    p['values'].extend(values)
                    p['count'] += len(samples)
                    p['last'] = time.monotonic()
                while p['stamps'] and p['stamps'][0] < now - WINDOW - 2:
                    p['stamps'].popleft()
                    p['values'].popleft()
                x = np.asarray(p['stamps']) - now
                y = np.asarray(p['values'], dtype=float)
                # Break the line for large gaps; do not interpolate missing data.
                if len(x) > 1:
                    gaps = np.flatnonzero((np.diff(x) > max(0.35, 3/p['rate'])) | (np.diff(x) <= 0)) + 1
                    x = np.insert(x, gaps, np.nan)
                    y = np.insert(y, gaps, np.nan)
                p['line'].set_data(x, y)
                valid = y[np.isfinite(y) & (x >= -WINDOW) & (x <= 0)]
                if len(valid) > 2:
                    low, high = float(valid.min()), float(valid.max())
                    margin = max(0.15 if p['name'] == 'ZephyrECG' else 1.0, (high-low)*0.15)
                    p['ax'].set_ylim(low-margin, high+margin)
                live = p['last'] is not None and time.monotonic()-p['last'] < 3
                p['status'].set_text(f"{'LIVE' if live else 'WAITING'} | {p['rate']:.3f} Hz | Samples: {p['count']:,}")
                p['status'].set_color(p['color'] if live else '#ffa500')
            for name, inlet in metric_inlets.items():
                samples, _ = inlet.pull_chunk(timeout=0, max_samples=256)
                if samples:
                    latest[name] = (samples[-1], time.monotonic())
            m = metric_value('ZephyrDerived')
            if m is None:
                metric_text.set_text('COMPUTED | waiting for fresh metrics')
            else:
                hr, br, rmssd, sdnn, ecg_s, resp_s, rr_count = m
                metric_text.set_text(f'COMPUTED | HR {fmt(hr)} bpm  |  BR {fmt(br)} rpm  |  RMSSD {fmt(rmssd)} ms  |  SDNN {fmt(sdnn)} ms  (60 s HRV)')
            m = metric_value('ZephyrSummary')
            if m is None:
                device_text.set_text('DEVICE | summary unavailable or waiting')
            else:
                hr, br, hrv, hc, bc, hf, bf, vf, version, status_word = m
                # Withhold metrics if a quality flag is set or unavailable.
                def shown(v, flag):
                    return fmt(v) if flag == 0 else '--'
                device_text.set_text(f'DEVICE | HR {shown(hr,hf)} bpm  |  BR {shown(br,bf)} rpm  |  HRV {shown(hrv,vf)} ms  |  HR confidence {fmt(hc,0)}%  |  summary V{fmt(version,0)}')
            return [artist for p in panels for artist in (p['line'], p['status'])] + [metric_text, device_text]

        animation = FuncAnimation(fig, update, interval=40, blit=False, cache_frame_data=False)
        plt.show()
    finally:
        for p in panels:
            p['inlet'].close_stream()
        for inlet in metric_inlets.values():
            inlet.close_stream()
        plt.close(fig)


if __name__ == '__main__':
    main()
