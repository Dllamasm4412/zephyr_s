import time
import numpy as np
import matplotlib.pyplot as plt

from collections import deque
from matplotlib.animation import FuncAnimation
from pylsl import StreamInlet, resolve_byprop

# -----------------------------------------
# Configuration
# -----------------------------------------
WINDOW_SECONDS = 10
UPDATE_INTERVAL_MS = 40

# -----------------------------------------
# Connect to Zephyr LSL stream
# -----------------------------------------
print("Searching for Zephyr ECG...")

streams = resolve_byprop(
    "name", "ZephyrECG", timeout=10
)

if not streams:
    raise RuntimeError("Zephyr ECG stream not found.")

inlet = StreamInlet(streams[0])
inlet.open_stream(timeout=5)

fs = int(streams[0].nominal_srate())

print(f"Connected! Sampling rate: {fs} Hz")

# -----------------------------------------
# Rolling data buffer
# -----------------------------------------
n_samples = fs * WINDOW_SECONDS

buffer = deque(
    [np.nan] * n_samples,
    maxlen=n_samples
)

time_axis = (
    np.arange(n_samples) - n_samples + 1
) / fs

total_samples = 0
last_received = None

# -----------------------------------------
# Create visualization
# -----------------------------------------
fig, ax = plt.subplots(figsize=(13, 5))

fig.patch.set_facecolor("#101418")
ax.set_facecolor("#101418")

line, = ax.plot(
    time_axis,
    np.array(buffer),
    color="#40E0A0",
    linewidth=1.3
)

ax.set_title(
    "ZEPHYR | LIVE ECG",
    color="white",
    fontsize=16,
    pad=20
)

ax.set_xlabel("Time (seconds)", color="white")
ax.set_ylabel("Amplitude (mV)", color="white")

ax.set_xlim(-WINDOW_SECONDS, 0)
ax.set_ylim(-1, 2)

ax.tick_params(colors="white")
ax.grid(True, color="#344047", alpha=0.6)

for spine in ax.spines.values():
    spine.set_color("#344047")

status = ax.text(
    0.02, 0.95,
    "Waiting for samples...",
    transform=ax.transAxes,
    color="#40E0A0",
    fontsize=11,
    verticalalignment="top"
)

# -----------------------------------------
# Real-time update
# -----------------------------------------
def update(frame):

    global total_samples, last_received

    samples, timestamps = inlet.pull_chunk(
        timeout=0.0,
        max_samples=4096
    )

    if samples:

        values = np.asarray(samples)[:, 0]

        buffer.extend(values)
        total_samples += len(values)
        last_received = time.monotonic()

        waveform = np.asarray(buffer)

        line.set_ydata(waveform)

        # Automatic amplitude scaling
        valid = waveform[np.isfinite(waveform)]

        if len(valid) > 10:

            low = np.min(valid)
            high = np.max(valid)

            margin = max(
                0.15, (high - low) * 0.15
            )

            ax.set_ylim(
                low - margin,
                high + margin
            )

    receiving = (
        last_received is not None
        and time.monotonic() - last_received < 2
    )

    status.set_text(
        f"{'LIVE' if receiving else 'WAITING'}"
        f"  |  {fs} Hz"
        f"  |  Samples: {total_samples:,}"
    )

    status.set_color(
        "#40E0A0" if receiving else "#FFA500"
    )

    return line, status


animation = FuncAnimation(
    fig,
    update,
    interval=UPDATE_INTERVAL_MS,
    blit=False,
    cache_frame_data=False
)

plt.tight_layout()

try:
    plt.show()
finally:
    inlet.close_stream()
