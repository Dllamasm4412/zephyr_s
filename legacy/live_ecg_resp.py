"""Two-panel, unfiltered Zephyr LSL waveform viewer on one host time axis."""
from collections import deque
import time
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from pylsl import StreamInlet, resolve_byprop, local_clock

WINDOW = 20.0


def main():
    plt.style.use('dark_background')
    fig, axes = plt.subplots(2, 1, figsize=(13, 7), sharex=True)
    fig.patch.set_facecolor('#101418')
    fig.suptitle('ZEPHYR | LIVE ECG + RESPIRATION', fontsize=17)
    panels = []
    try:
        for ax, name, title, unit, color in zip(
            axes, ['ZephyrECG', 'ZephyrResp'], ['ECG', 'Respiration'],
            ['Amplitude (mV)', 'Chest expansion (a.u.)'], ['#40e0a0', '#65b8ff']
        ):
            print(f'Searching for {name}...', flush=True)
            streams = resolve_byprop('name', name, timeout=10)
            if not streams:
                raise RuntimeError(f'{name} not found. Start stream_ecg_resp.py first.')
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
        fig.tight_layout(rect=(0, 0, 1, .95))

        def update(_):
            now = local_clock()
            for p in panels:
                samples, stamps = p['inlet'].pull_chunk(timeout=0, max_samples=8192)
                if samples:
                    p['stamps'].extend(stamps)
                    p['values'].extend(np.asarray(samples)[:, 0])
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
            return [artist for p in panels for artist in (p['line'], p['status'])]

        animation = FuncAnimation(fig, update, interval=40, blit=False, cache_frame_data=False)
        plt.show()
    finally:
        for p in panels:
            p['inlet'].close_stream()
        plt.close(fig)


if __name__ == '__main__':
    main()
