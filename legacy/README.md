# Bring-up scripts (v0.1–v0.2)

The first working steps of the native macOS route, kept for provenance. They have been superseded by the `zephyr` package.

| Script | Stage in ZEPHYR_PROJECT_LOG.md |
|---|---|
| `test_native_bluetooth.py` | B: native IOBluetooth pairing and connection |
| `test_rfcomm.py` | C: SDP and RFCOMM channel |
| `test_ecg.py` | D: raw ECG enable, capture and decode |
| `ecg_lsl.py`, `stream_ecg.py`, `test_lsl.py`, `live_ecg.py` | E: ECG → LSL and viewer |
| `stream_ecg_resp.py`, `live_ecg_resp.py` | F: ECG + respiration → LSL and viewer |

Change in v0.7: the hard-coded device address and serial were replaced by the `ZEPHYR_ADDRESS` and `ZEPHYR_SERIAL` environment variables. Run them from inside this folder, for example `ZEPHYR_ADDRESS=XX:XX:XX:XX:XX:XX python test_rfcomm.py`.
