from pylsl import StreamInlet, resolve_byprop

print("Searching for Zephyr ECG...")

streams = resolve_byprop(
    "name", "ZephyrECG", timeout=10
)

if not streams:
    raise RuntimeError("ECG stream not found")

inlet = StreamInlet(streams[0])

print("Connected to LSL stream")
print("Sampling rate:", streams[0].nominal_srate())

try:
    while True:
        samples, timestamps = inlet.pull_chunk(
            timeout=2.0
        )

        if samples:
            print(
                f"Received {len(samples)} samples | "
                f"Last value: {samples[-1][0]:.3f} mV"
            )

except KeyboardInterrupt:
    pass

finally:
    inlet.close_stream()
