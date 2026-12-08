# Zephyr BioHarness acquisition toolkit (macOS, LSL)

Research software for acquiring raw physiological signals from a **Medtronic Zephyr BioHarness 3** on **macOS**, publishing them to **Lab Streaming Layer (LSL)**, recording sessions locally, and recomputing metrics offline.

It talks to the device directly over Bluetooth Classic RFCOMM using Apple's IOBluetooth framework through PyObjC. It does **not** need OmniSense, the Medtronic SDK, PyBluez, or Xcode.

> **Research use only.** This is not a medical device. Nothing in this repository is clinically validated. Waveform-derived metrics are exploratory. Timestamps are host-arrival approximations, not synchronized acquisition times. See [Known limitations](#known-limitations).

It was developed for PhD research at the University of Colorado Boulder on physiological computing, brain–body interfaces, closed-loop arousal regulation, and multimodal (ECG, respiration, PPG, EEG) signal processing. It started from [labstreaminglayer/App-Zephyr](https://github.com/labstreaminglayer/App-Zephyr); see [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md).

## Status at a glance

| Capability | Status |
|---|---|
| Native IOBluetooth connection, SDP, RFCOMM channel | **Verified on hardware** (v0.1) |
| Raw ECG → LSL; ECG + respiration → LSL; live viewer | **Verified on hardware** (v0.1–v0.2) |
| ECG, respiration, native R-R, summary V3 and derived ECG metrics, live dashboard | **Observed live on hardware** (v0.4): data flowed; no accuracy validation |
| Respiration consensus estimator (v0.5) | Observed live, **qualitative only** |
| Framing, CRC, decoding, packet loss/duplicate detection, QRS/HR/HRV, respiration estimators | **Verified by offline tests** (synthetic data) |
| Session recording (raw RFCOMM bytes, CSV, manifest, events) and offline replay/integrity checks | **Offline tests only**; hardware recording **pending** |
| v0.7 package layout and CLI (`zephyr stream/discover/...`) | Offline tests; numerically and structurally equivalent to v0.6; **hardware run pending** |
| Device clock mapping, synchronization, XDF, accelerometer, public-dataset benchmarks | **Planned**: see [docs/ROADMAP.md](docs/ROADMAP.md) |

## Supported hardware and OS

- **Device:** Zephyr BioHarness 3, tested with one unit. The exact hardware part number and firmware version are not yet recorded.
- **OS:** macOS for acquisition (tested on Apple Silicon with an x86_64 Python 3.11 under Rosetta 2). Offline processing, recording verification and replay are platform-independent and run in CI on Linux and macOS.
- **Python:** 3.11 or newer.

## Installation

```bash
git clone https://github.com/Dllamasm4412/zephyr_s.git
cd zephyr_s
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[macos,dev]"     # use ".[dev]" on Linux (offline tools only)
```

> **macOS with iCloud "Desktop & Documents" sync:** iCloud sets the *hidden* flag on files inside dot-folders such as `.venv`, and Python ≥ 3.11.8 then skips the `.pth` file that editable installs rely on. The result is intermittent `ModuleNotFoundError: zephyr`. Put the virtual environment outside synced folders, for example `python3.11 -m venv ~/.venvs/zephyr`, or use a non-editable install (`pip install ".[macos]"`). Tests are unaffected: pytest imports from `src/` directly.

To reproduce the exact package versions used for live testing on macOS:

```bash
python -m pip install -r requirements-lock-macos.txt && python -m pip install -e . --no-deps
```

## Bluetooth setup

1. Pair the BioHarness in **System Settings → Bluetooth**. If the Settings connection appears to hang, that is expected; the toolkit opens its own connection.
2. Find its address:
   ```bash
   zephyr discover          # lists paired devices; Zephyr units advertise as "BH <serial>"
   ```
3. Tell the toolkit which device to use, in any one of these ways. The first one found wins.
   - `zephyr stream --address XX:XX:XX:XX:XX:XX`
   - `export ZEPHYR_ADDRESS=XX:XX:XX:XX:XX:XX`
   - `cp config.example.toml config.local.toml`, then edit it. `config.local.*` is git-ignored.

   The LSL source-ID prefix defaults to the serial in the paired device name. Override it with `--serial` or `ZEPHYR_SERIAL`.

## Usage

```bash
zephyr stream                                    # stream ECG, respiration, R-R, summary, derived metrics to LSL
zephyr stream --record --label rest_baseline     # also archive the session under recordings/
zephyr dashboard                                 # in a second terminal: live waveforms and metrics
zephyr validate recordings/<session>             # integrity check of a stopped recording
zephyr replay recordings/<session> --output recordings/<session>/recomputed_metrics.csv
```

`python -m zephyr ...` is equivalent. Useful `stream` options:

- `--no-rr` / `--no-summary`: skip optional streams if the device rejects them.
- `--record-dir DIR`: choose where sessions are saved.

Stop with **Ctrl+C**. The streams are then disabled on the device and the recording is finalized. Run only one publisher at a time.

## Signals and LSL streams

| Stream | Type | Channels (unit) | Rate | Notes |
|---|---|---|---|---|
| `ZephyrECG` | ECG | `ECG1` (millivolts) | 250 Hz | 10-bit packed, 0.025 mV/count, invalid samples → NaN |
| `ZephyrResp` | Respiration | `Respiration` (unnormalized) | 1000/56 ≈ 17.857 Hz | chest-expansion units |
| `ZephyrRtoR` | Misc | `RtoR` (milliseconds) | 1000/56 Hz | native signed values, held between beats; sign alternation marks a new R wave |
| `ZephyrSummary` | Misc | `heart_rate` (bpm), `respiration_rate` (breaths/min), `device_hrv` (ms), `heart_rate_confidence` (%), `breathing_rate_confidence` (%), `heart_rate_unreliable`, `respiration_rate_unreliable`, `hrv_unreliable` (binary), `summary_version`, `status_word` (bitmask) | 1 Hz | selected subset of summary V2/V3; device HRV definition unconfirmed |
| `ZephyrDerived` | Metrics | `ecg_hr` (bpm), `waveform_resp_rate` (breaths/min), `ecg_rmssd_60s`, `ecg_sdnn_60s` (ms), `ecg_contiguous_seconds`, `resp_contiguous_seconds` (s), `ecg_rr_count_60s` (count) | irregular, ~1 Hz | computed on the host from the raw waveforms |

Source IDs are `<serial>-ECG`, `-Resp`, `-RtoR`, `-Summary`, `-Derived`. Each stream carries a `timestamp_method` description field. Device-reported and host-computed metrics are kept in separate streams and are never mixed.

## Processing (exploratory)

- **ECG / HR:** two-view QRS detector inspired by Pan–Tompkins (derivative energy and polarity-independent amplitude). It uses adaptive local thresholds, requires ≥ 90 % detector agreement, and refines the fiducial on a 0.7–40 Hz band. HR is the median of the latest ≤ 5 accepted R-R intervals. Windows with suspect beats are withheld, never imputed.
- **HRV:** RMSSD and SDNN over a 60 s window with ≥ 20 screened intervals. These are ultra-short, exploratory values, not standard 5-minute HRV.
- **Respiration:** a 0.08–0.7 Hz consensus of peak/trough cycles, autocorrelation and a Hann periodogram. The v0.4.1 estimator is kept as `legacy_resp_metrics` and reported alongside for comparison.
- **Baselines:** the v0.3 estimators live in `zephyr.processing.baselines.v03` for benchmarking.

Algorithm details, thresholds and every validation result are recorded in [ZEPHYR_PROJECT_LOG.md](ZEPHYR_PROJECT_LOG.md).

## Recording and replay

`--record` creates `recordings/<UTC-timestamp>_<label>/` containing:

- `rx.bin`: every received RFCOMM byte, before parsing.
- `events.jsonl`: ordered events: RX offsets, TX attempts and results, publishes, metric diagnostics.
- One CSV per stream: the exact values sent to LSL, with packet sequence, device timestamp bytes and host LSL time.
- `manifest.json`: label, device, schemas, package versions, status and totals.

`zephyr replay` re-parses `rx.bin` in order and checks it against the CSVs, events and manifest. It detects truncation, edits, reordering and count mismatches, then recomputes the metrics with the current algorithms. This is a consistency check, not cryptographic tamper-proofing. Recordings from v0.6 are readable by v0.7.

**Recordings are personal physiological data.** `recordings/`, `captures/`, `*.bin` and `*.xdf` are git-ignored. Do not commit or share them without consent, and follow your IRB protocol for participant data. **Git-ignored does not mean local-only.** If the repository sits in an iCloud-, Dropbox- or OneDrive-synced folder, such as a synced `~/Desktop`, the default `recordings/` folder is uploaded to that cloud. Use `--record-dir` to point at an unsynced location approved by your data-management plan, for example `--record-dir ~/ZephyrRecordings`.

## Architecture

```mermaid
flowchart LR
  BH[BioHarness 3] -- RFCOMM --> BT[bluetooth_macos<br/>IOBluetooth session]
  BT -- raw bytes --> PUB[streaming.Publisher]
  PUB --> PR[protocol<br/>framing · CRC · decode]
  PUB --> MET[processing<br/>QRS · HR/HRV · respiration]
  PUB --> LSL[(LSL outlets)]
  PUB -. optional .-> REC[recording<br/>rx.bin · CSV · manifest]
  LSL --> DASH[dashboard]
  REC --> REP[replay / validate]
  REP --> PR
  REP --> MET
```

Only `bluetooth_macos` touches IOBluetooth. Only `streaming` and `dashboard` touch pylsl, and both import it lazily. `protocol`, `processing`, `recording` and `replay` are pure Python, NumPy and SciPy, so they are testable on any OS.

```
src/zephyr/       canonical package (cli, config, protocol, streaming, bluetooth_macos, processing/, recording, replay, dashboard)
tests/            offline tests (synthetic fixtures, fake LSL; no hardware)
reference/v0.6/   frozen v0.6 scripts: regression reference and fallback (see its README)
legacy/           v0.1–v0.2 bring-up scripts, kept for provenance
upstream/         original App-Zephyr sources (GPL-2.0), unmodified, not imported
docs/             audits, migration report, roadmap
```

## Testing

```bash
python -m pytest              # all offline tests; never opens Bluetooth or an LSL network connection
```

The suite contains the 24 v0.6 tests, plus new tests for LSL stream definitions, configuration and the CLI. It also checks equivalence against `reference/v0.6`: the moved code must be structurally identical and produce identical outputs on identical inputs. One test uses a private historical ECG capture and is skipped unless `tests/fixtures/private/` contains it. Passing tests are **not** hardware validation.

## Known limitations

- LSL timestamps are host packet-arrival times (last sample of the chunk), not device acquisition time. The device timestamp bytes are archived but not yet decoded or mapped. Cross-modality alignment is therefore approximate.
- Packet-loss counts are modulo-256 sequence estimates.
- No independent reference validation of HR, HRV or respiration. No public annotated-dataset benchmark yet.
- Respiration thresholds are heuristic. Regular movement can mimic breathing, and abrupt rate changes can be rejected.
- The meaning of status word 0 and the definition of device HRV are unconfirmed. Affected values are withheld or labeled.
- Acquisition is macOS only. Accelerometer data is not acquired.
- Not suitable for clinical decisions or, until validated, closed-loop control.

## License and attribution

This project is derived from, and informed by, [App-Zephyr](https://github.com/labstreaminglayer/App-Zephyr) © 2020–2021 Syntrogi Inc. dba Intheon, released under the GNU General Public License v2. This repository is distributed under the same license; see [COPYING](COPYING). [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md) explains what came from the original project and what was developed here. [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) lists the dependency licenses, and [docs/LICENSE_AUDIT.md](docs/LICENSE_AUDIT.md) gives the reasoning.
