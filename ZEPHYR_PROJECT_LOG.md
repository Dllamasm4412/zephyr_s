# Zephyr native macOS acquisition — living project log

**Revision:** 0.7 | **Updated:** 2026-12-07 | **Status:** v0.7 structural release (package `zephyr`, CLI, CI); algorithms unchanged from v0.6. v0.4 acquisition and metrics live observed; user says v0.5 looks OK for now (qualitative only); v0.6 local recording and offline replay software-tested, Mac hardware recording pending.

## 1. Goal and constraints

Build a reproducible research-oriented acquisition pipeline for the Medtronic Zephyr BioHarness using native macOS Bluetooth Classic RFCOMM, Python and Lab Streaming Layer (LSL). Avoid OmniSense, the paid SDK, PyBluez and additional hardware. Preserve raw waveforms; separate firmware estimates from independent waveform-derived estimates (algorithmically independent, not independent instrumentation). Potential integration: GrooveGen closed-loop research, EEG/PPG synchronization, and multimodal physiological modeling. Not a clinical monitor or a validated experimental reference yet.

## 2. Environment and device

- MacBook Pro, VS Code, zsh; repository `~/Desktop/PhD/Zephyr_LSL/App-Zephyr` cloned from https://github.com/labstreaminglayer/App-Zephyr .
- Python 3.11.12 in `.venv`; Python 3.14.7 also installed outside the environment. The installed packages showed x86_64 wheels; actual Mac architecture / Rosetta status is not independently verified.
- Installed: pylsl 1.19.1 (native library reports 118), cbitstruct 1.2.1, NumPy 2.4.6, Matplotlib 3.11.2, pyserial 3.5, `pyobjc-framework-IOBluetooth` (version not recorded). SciPy 1.17.1 installed successfully on user's Mac (v0.4 test).
- Device advertised name `BH <serial>`, Bluetooth address and serial number [withheld from the public log; kept in the owner's local config]. Exact hardware part number and firmware version still unverified.
- Bluetooth settings connection appeared to hang; native IOBluetooth worked. PyBluez build failed because `xcodebuild` required full Xcode. No need to install Xcode for the working native route.
- Bluetooth paired, native connection successful, SDP exposed Serial Port service `iSerial Port 1.` on RFCOMM channel 1. Initial callbacks received 5-byte messages.

## 3. Protocol and data design

| Stream | Incoming ID | Enable ID | Payload bytes | Samples/packet | Rate | Units |
|---|---|---|---:|---:|---:|---|
| ZephyrECG | 0x22 | 0x16 | 88 | 63 | 250 Hz | mV |
| ZephyrResp | 0x21 | 0x15 | 32 | 18 | 1000/56 Hz | chest expansion a.u. |
| ZephyrRtoR | 0x24 | 0x19 | 45 | 18 | 1000/56 Hz | signed ms |
| ZephyrSummary | 0x2B | 0xBD | 71 | 1 | 1 Hz | mixed |
| ZephyrDerived | host | n/a | n/a | 1 | ~1 update/s, irregular LSL stream | mixed |

Frame = STX 0x02, ID, payload length, payload, CRC-8 over payload (reflected 0x8C), finalizer ETX 0x03 / ACK 0x06 / NAK 0x15. Streaming payload starts with sequence (1 byte) and device timestamp (8 bytes). ECG and respiration are packed 10-bit little-endian values, offset by 512, with zero code invalid; ECG scales by 0.025 mV/count. R-R samples are signed little-endian 16-bit values; repeated held values and alternating sign encode new R-wave detection, so do not treat each sample as an independent interval. Summary supports versions 2 and 3. Summary interval command uses two payload bytes `[1,0]` to enable at 1 s, `[0,0]` to disable. Other stream toggles use `[1]`/`[0]`. Lifesign command `0x23` every 2 seconds. No firmware or log erase commands.

LSL raw waveform names and source IDs retained from working scripts. The new `ZephyrSummary` is a selected 10-channel schema, NOT a full upstream summary stream. Labels: heart_rate, respiration_rate, device_hrv, heart_rate_confidence, breathing_rate_confidence, heart_rate_unreliable, respiration_rate_unreliable, hrv_unreliable, summary_version, status_word. Missing V3 breathing confidence is NaN. Status word zero is treated conservatively as unknown pending vendor confirmation; GUI withholds corresponding metrics. Device HRV definition/window is not yet confirmed; don't label it RMSSD/SDNN. Native RR plot displays magnitude only; LSL retains signed original values.

`ZephyrDerived` channels: ecg_hr, waveform_resp_rate, ecg_rmssd_60s, ecg_sdnn_60s, ecg_contiguous_seconds, resp_contiguous_seconds, ecg_rr_count_60s.

## 4. Evidence and chronological milestones

| Stage | Status / evidence |
|---|---|
| A: Venv and libraries | Verified by user terminal; LSL import returned 118. |
| B: Native Bluetooth | `test_native_bluetooth.py`: paired=True, openConnection status 0; closed cleanly. |
| C: RFCOMM | `test_rfcomm.py`: SDP status 0; RFCOMM channel 1 open; 3 callbacks of 5 bytes. |
| D: Raw ECG | `test_ecg.py`: enable/disable ACKs; captured 79 x 93-byte frames, seq 0..78, 4,977 samples, 19.908 s represented, CRC all valid, no sequence gaps in this capture. |
| E: ECG LSL | `test_lsl.py` received repeated 504-sample chunks at nominal 250 Hz (441 also observed; chunk size alone not evidence of packet loss). `live_ecg.py` screenshot showed repeated ECG-like peaks. |
| F: ECG + respiration | User confirmed working 2026-12-07; screenshot shows 17,829 ECG samples and 1,278 respiration samples, both LIVE. No independent accuracy or synchronization validation. |
| G: Metrics + native RR + summary | New scripts prepared 2026-12-07. Offline tests pass; hardware test pending. |

## 5. Files and how to run

Keep baseline scripts unchanged: `test_native_bluetooth.py`, `test_rfcomm.py`, `test_ecg.py`, `ecg_lsl.py`, `stream_ecg.py`, `test_lsl.py`, `live_ecg.py`, `stream_ecg_resp.py`, `live_ecg_resp.py`.

v0.3 new files: `stream_zephyr_metrics.py` (publisher), `zephyr_metrics.py` (algorithms), `live_zephyr_metrics.py` (dashboard), `test_zephyr_metrics_offline.py` (offline tests), this `ZEPHYR_PROJECT_LOG.md`.

Copy all new files into App-Zephyr. Do not run two publishers at once. Stop old scripts with Ctrl+C. In VS Code:

```bash
cd ~/Desktop/PhD/Zephyr_LSL/App-Zephyr
source .venv/bin/activate
python -m pip install scipy
python -m unittest -v test_zephyr_metrics_offline
python -u stream_zephyr_metrics.py
```

In a second terminal, same directory:

```bash
source .venv/bin/activate
python live_zephyr_metrics.py
```

Expect ACK for 0x16, 0x15, 0x19, 0xBD; report counters every 2 seconds. New LSL outlets should appear. If summary is rejected, restart publisher with `--no-summary`; if native RR rejected, use `--no-rr`. Can combine both flags. The original ECG+respiratory publisher remains a fallback. Viewer tolerates missing optional streams but must be restarted to discover them later.

## 6. v0.3 estimation decisions and validation limits

Raw ECG and respiration LSL channels are not filtered by the new algorithms. Metrics are computed from contiguous sample buffers in the publisher using SciPy zero-phase filters and sample indices (not Bluetooth arrival intervals). ECG: positive R-peak heuristic, 5–20 Hz filter, min peak distance 300 ms, median RR over last 12 s for HR. HRV: 60 s waveform window, minimum 20 accepted RR intervals; RMSSD = root mean square successive RR differences, SDNN = sample standard deviation of RR intervals. Respiration: 0.08–0.7 Hz filter, peak periods, 30–45 s input with at least 3 complete accepted intervals. Conservative heuristic rejects suspect interval windows, flat signals, invalid samples; packet sequence gaps reset corresponding buffer. A 3 s stream stall also resets buffers. Edge exclusions reduce filter transients. No artifact correction, polarity adaptation, ectopic beat classification or formal signal quality validation; false estimates remain possible. These are exploratory ultra-short HRV estimates, not standard 5-min HRV and not necessarily NN intervals. Raw device summary estimates are separately labeled and may use different integration windows. NaN / `--` is intentional during warm-up, bad quality or missing streams.

Offline test results (Linux container, not Mac hardware): 7 tests passed: command bytes, CRC rejection, fragmented/coalesced RR packets, summary V2/V3 offsets and invalid codes, synthetic 75 bpm ECG / 12 breaths/min respiration, gaps and warm-up, actual historical ECG decode. Historical ECG capture: 79 CRC-valid packets, 4,977 finite samples. The original capture is not included in the bundle for privacy; its offline test will skip on the user's Mac unless the original text file is present. Syntax checks passed. Mac live transport/dashboard changes still need testing. No claim of end-to-end timing accuracy or clinical validity.

## 7. Acceptance test for this stage (pending)

- [ ] Install SciPy successfully in existing venv; offline unit tests pass (historical capture test can skip).
- [ ] Confirm all four command ACKs, continuous data for ECG, respiration, RR and summary; report any unsupported summary packets.
- [ ] Verify 3 waveforms and both metrics rows; observe 12 s HR / 30–45 s respiration / 60+ s HRV warm-up, allow longer for slow respiration or invalid windows.
- [ ] Record the actual terminal report, summary version, quality flags, sample counters and screenshot; compare estimates at rest (agreement is not independent accuracy validation).
- [ ] Normal comfortable breathing then slower comfortable breathing: check that waveform and estimated breathing rate change in expected direction.
- [ ] Ctrl+C clean stop and verify stream disable ACKs; restart works without duplicate outlets.

## 8. Next research milestones

1. Finish v0.3 physical validation, document the native summary HRV definition and invalid-status semantics, add native RR sign-transition extraction and compare like-for-like HRV metrics over matched windows.
2. Add original binary capture + per-packet device timestamps and sequence logs, CSV/XDF recording, configuration metadata and reproducible run IDs.
3. Implement device-to-host clock mapping, characterize timestamp semantics (first vs last sample), drift, buffering delay, synchronization with EEG/PPG; current LSL timestamps remain host packet-arrival approximations. Do not assume waveform panels have sample-accurate alignment.
4. Add accelerometer and motion/quality features; validate packet loss under full bandwidth, endurance, disconnect/reconnect, battery, stopping and recovery. Current loss counters are modulo-256 estimates, not absolute ground truth across resets/wraps.
5. Validate ECG/respiration and derived metrics against independent references; compare filters and artifact rejection with annotated signals. Before participant work, assess protocol/IRB implications and study-specific requirements.

## 9. Sources

- Upstream Intheon App-Zephyr (GPL-2.0): https://github.com/labstreaminglayer/App-Zephyr
- Packet definitions: https://github.com/labstreaminglayer/App-Zephyr/blob/main/core/protocol.py
- Summary update command: https://github.com/labstreaminglayer/App-Zephyr/blob/main/core/interface.py
- LSL outlet schema reference: https://github.com/labstreaminglayer/App-Zephyr/blob/main/main.py
- User terminal outputs and screenshots from this conversation, 2026-12-04 to 2026-12-07.

## 10. Change log and continuity convention

> Privacy note (v0.7): hardware identifiers and the owner's own physiological readings were withheld from this public copy of the log. The unredacted log is preserved in the owner's local pre-v0.7 backup. Comparisons (differences, counts, test results) are retained.


- 0.1: working native RFCOMM transport and ECG LSL pipeline.
- 0.2: ECG + respiration publisher and combined viewer, confirmed live.
- 0.3: native signed RR, selected summary metrics, independent waveform-derived estimates, three-panel viewer, offline tests; hardware validation pending.
- 0.4 / 0.4.1: adaptive two-view QRS detector; respiration diagnostics (§11–12).
- 0.5: respiration consensus estimator (§13).
- 0.6: local recording and offline replay (§14).
- 0.7: package, CLI, configuration, tests, CI; no algorithm change (§15). Formal release history: CHANGELOG.md.

Update this file in the conversation whenever a stage is implemented, tested, rejected, or revised. Append evidence, changed filenames, decisions and remaining blockers; don't mark untested work complete. Keep a local copy in the repository (preferably commit with code). If a new conversation is needed, attach the latest log and relevant scripts. The chat attachment is a snapshot, not a live synced file on the Mac.


## 11. Revision 0.4 — adaptive ECG heart-rate and beat timing estimator

User requested a more sophisticated and precise HR algorithm. Existing v0.3 was inspected: single positive-polarity peak finder on 5–20 Hz ECG, global prominence threshold, median RR over a 12 s window. Prior GrooveGen PPG estimator is a different modality; exact earlier algorithm source was not supplied in this turn and has not been reused.

Implementation: `zephyr_qrs.py` adds two-view detection (squared derivative energy with 80 ms centered integration and absolute QRS-band amplitude), adaptive robust local thresholds on 2 s blocks with neighboring context, 200 ms candidate separation / 250 ms anchor refractory, polarity-independent localization, broader 0.7–40 Hz filtered fiducial refinement, one-to-one matching within 75 ms and minimum 90% detector agreement. Withhold estimates for unmatched interior beats, poor coverage, flat/invalid/clipping/high-noise signals, or suspect RR intervals. Agreement is not a probability of correctness; the two views share a filtered input and can make correlated mistakes. No search-back or imputation; no ectopic beat classification. This is Pan–Tompkins-inspired, not a reproduction of the original algorithm or a validated XQRS implementation.

`zephyr_metrics.py`: retain 12 s continuous warm-up, estimate HR from median of latest up to 5 accepted RR intervals (minimum 3); 60 s HRV window unchanged, now uses refined beat locations; 0.30–2.0 s RR screening and 35% deviation screening remain conservative. Windowed zero-phase processing excludes 0.5 s at both ends; not strictly causal and introduces latency. A dominant QRS extremum may be a non-R fiducial in complex morphology. Sample resolution is 4 ms at 250 Hz, not guaranteed timing accuracy. No sub-sample timing claims. Raw ECG, respiration, signed RR, device summary and seven-channel ZephyrDerived schema remain unchanged. Publisher logs QRS agreement and HR quality reason every report; viewer remains identical. Preserve v0.3 baseline in `zephyr_metrics_v03_baseline.py`.

Install v0.4 as a separate directory to preserve v0.3 and known-good acquisition. From App-Zephyr: `mkdir -p metrics_v04; unzip ~/Downloads/zephyr_metrics_v0_4.zip -d metrics_v04`; activate existing `.venv`, install scipy if needed, `cd metrics_v04`; `python -m unittest -v test_zephyr_metrics_offline test_zephyr_qrs`; `python -u stream_zephyr_metrics.py`; in second terminal activate parent venv and run `python live_zephyr_metrics.py` from metrics_v04. Stop previous publisher first.

### Offline results

- 12 tests passed (7 existing plus 5 added; one original capture test will skip on Mac unless source supplied); syntax checks pass. Five synthetic modes (clean, inverted, amplitude changes, tall T waves, moderate Gaussian noise plus 60 Hz interference) recover all 74 eligible beats within 12 ms; clean HR 75 bpm for both.
- Inverted synthetic waveform: mean absolute fiducial timing error 40.0 ms (v0.3) vs 0.0 ms (v0.4, exact sample-aligned synthetic construction; not real-world accuracy).
- Synthetic gradual acceleration: reference recent-five RR HR 93.38 bpm; baseline 88.76; new 93.17. Target is defined over recent five intervals, so demonstrates responsiveness, not general superiority.
- Flat, noise-only, final noise burst and deliberately missing recent beat produce unavailable HR/HRV on these fixtures. Gap and invalid sample reset tests still pass.
- Historical user capture: all 79 frames / 4,977 samples decode, 18 matched interior QRS fiducials, detector agreement 100%; unannotated, too short for HRV and not independent accuracy evidence. Old vs new HR differed by 2.9 bpm [withheld: personal value] (different averaging windows, not accuracy comparison). Original personal recording not bundled.
- Public annotated-data benchmark not run: WFDB unavailable in container, installation attempt failed; Mac hardware unavailable. No claim of clinical validity or research-grade accuracy.

### Next acceptance criteria

Run live v0.4 for at least 2 min, capture quality reasons and device HR / computed HR agreement; test comfortable posture change, slow breathing, brief movement and recovery, and gap handling. Validate against expert-annotated public ECG (MIT-BIH Arrhythmia Database and Noise Stress Test Database) using one-to-one beat matching, sensitivity, PPV, timing MAE, HR error, valid-estimate coverage, and matched time windows; include WFDB XQRS as an independent detector benchmark and use held-out records if tuning. Compare native signed RR sign transitions and device HR on matched windows, not ground truth. Preserve original samples and clock timestamps; validate latency and independent reference before any closed-loop physiological control.

References: Pan & Tompkins (1985), DOI 10.1109/TBME.1985.325532; WFDB XQRS docs https://wfdb.readthedocs.io/en/latest/processing.html; PhysioNet MIT-BIH https://physionet.org/content/mitdb/1.0.0/ ; Noise Stress Test https://physionet.org/content/nstdb/1.0.0/ .


## 12. Revision 0.4.1 — live acceptance evidence and respiration diagnostics

User reported Mac v0.4 unittest run: 12 total, 11 passed, one expected historical capture skip, zero failures, 0.278 s. SciPy 1.17.1 installed in existing Python 3.11 venv. Screenshot at 18:15 on 2026-12-07 shows all three raw waveform panels LIVE and both metric rows. ECG 23,940 samples at 250 Hz; respiration 1,692 samples at 17.857 Hz; native RR 1,674 samples at 17.857 Hz. Device summary V3 HR, BR and device HRV displayed [withheld: personal value], HR confidence 100%. Computed ECG HR, RMSSD and SDNN (60 s windows) displayed [withheld: personal value]; computed BR displayed --. This confirms live acquisition of ECG, respiration, RR, summary V3 and derived ECG metrics, not independent accuracy or zero packet loss. No publisher counters, ACK/stop results, raw respiration samples or matched beat timestamps supplied. Difference of 3.4 bpm may reflect unequal HR windows and variable intervals. Device HRV definition unknown. Native RR plot range [withheld: personal value]. Screenshot includes a double-peaked respiration excursion; it may cause extra peak detection, but exact rejection reason is unknown.

Inspection of v0.4 respiration estimator: 30 s minimum continuous valid samples, max 45 s; 0.08–0.7 Hz zero-phase filtering, peak prominence and separation, 2 s edge exclusions, minimum three complete intervals; rejects whole estimate if any period is outside 1.43–12.5 s or deviates >40% from the median. Gaps/invalid samples/stalls reset continuous buffer. Do not weaken quality checks without diagnosing actual failure.

Diagnostic-only v0.4.1 patch (ZIP contains all Python scripts, tests, updated log; use separate directory metrics_v041). `zephyr_metrics.py` adds optional respiration diagnostic output: exact rejection reason, continuous seconds, number of peaks, candidate periods, filtered amplitude span. `stream_zephyr_metrics.py` reports reason, seconds, peak count, and candidate periods alongside existing packet counters. No estimator thresholds, ECG algorithm, LSL schemas or dashboard behavior changed. Added `test_resp_diagnostics.py` checking warm-up, clean sinusoidal breathing, and unchanged estimates on several fixtures. Offline run: 14 tests total, 13 passed, one expected missing historical capture skip, no failures; Python syntax checks pass. Patch not yet run on Mac.

Next: collect 2–3 min of comfortable breathing and send publisher diagnostics for both finite and missing BR. Record raw waveform and native signed RR plus packet timing next; implement one-to-one beat/RR comparisons with matched windows; add respiration cycle candidate consensus (peak/trough and autocorrelation) only after evidence, test against annotated/known-rate reference. Existing public ECG benchmarks and hardware clock validation still pending. Keep v0.4 working version intact. No clinical or control-grade accuracy claims.

### Mac software acceptance — v0.4.1

User ran `python -m unittest -v test_zephyr_metrics_offline test_zephyr_qrs test_resp_diagnostics` in `metrics_v041` using the existing virtual environment. Result: 14 tests, 13 passed, one expected skip (historical personal ECG capture not bundled), zero failures, 0.338 s. Synthetic inverted ECG timing comparison (40.0 ms baseline vs 0.0 ms v0.4) and ramp tracking (93.38 bpm reference; 88.76 baseline; 93.17 v0.4) reproduced on Mac. Both new respiration diagnostic tests passed, including unchanged estimates on the tested fixtures. No new algorithm changes. Live v0.4.1 diagnostics remain pending: run publisher and viewer for approximately three minutes and retain terminal reports for finite and missing BR, including QRS agreement, BR quality, continuous duration, candidate periods and packet counters. Do not infer the actual respiration rejection reason or live acquisition quality from unit tests alone.


## 13. Revision 0.5 — respiration coverage and consensus

User reports that computed respiration rate is very similar to the device when available, but unavailable more often than not. Qualitative live observation only: no matched rate time series, exact rejection reasons, packet counters or raw respiration recording provided. Do not claim accuracy or assume the specific rejection cause.

Decision: retain v0.4 ECG/HR/HRV algorithms, native RR and summary decoding, Bluetooth transport, LSL schemas and dashboard unchanged. Add `zephyr_resp.py` with the exact v0.4.1 respiration estimator as `legacy_resp_metrics`, and a quality-gated consensus estimator exposed through `zephyr_metrics.resp_metrics`. Use 30 s continuous warm-up, 45 s maximum buffer, original 0.08–0.7 Hz band, original amplitude checks, and additional 8 s near-flat raw segment rejection. Gap/NaN/stall handling unchanged. Peak/trough candidates require at least 3 inlier intervals (within 25% of median, at least 60% of all intervals); autocorrelation uses normalized overlapping lag correlations, first sufficiently strong local maximum (>=0.55 and >=85% of largest local maximum); Hann periodogram requires >=55% in-band power around dominant peak (width max 1.5 rpm or 1.5*60/window_seconds). Agreement tolerance max(1.5 rpm, 15% of smaller estimate). Preserve old finite value when corroborated by at least one periodic method and not contradicted by the other if finite. Recovery requires ACF and spectral agreement and a corroborating peak or trough candidate; median of qualifying cycle estimates. Do not use the device-reported BR as input or substitute stale estimates. Correlated methods are not independent instruments; thresholds heuristic, not validated. Regular movement can mimic breathing and abrupt rate transitions can be rejected; strong harmonics may prevent recovery. Near-flat rejection is not apnea detection.

Diagnostics print legacy reason/value, peak and trough estimates, autocorrelation rate/correlation, spectral rate/concentration, selected method, and cumulative paired availability counts (legacy/current/recovered/lost out of continuous windows with >=30 s; all update calls reported separately to expose excluded warm-up/reset windows). Counts are overlapping windows, not independent statistical samples. Existing `test_resp_diagnostics.py` now explicitly imports legacy algorithm to preserve diagnostic-only test intent. Added five consensus tests.

Offline validation: 19 tests passed including original ECG capture, no failures; when private ECG fixture omitted, 18 passed/1 expected skip. Synthetic 45 s clean sinusoidal rates 6/9/12/18/24/30 rpm passed; double-peak fixture (180 s, fundamental 12 rpm, second harmonic 24 rpm with slowly changing phase, overlapping 45 s windows evaluated about once per second): baseline 11/134 finite (8.2%); v0.5 88/134 finite (65.7%), accepted v0.5 MAE 0.041 rpm. Selected synthetic challenge only, not representative of human data; 46 windows still rejected. Tests also reject specified seeded noise, mixed frequencies, strong harmonic ambiguity, flat/NaN/short input and a simulated pause; gap reset and coverage counters verified. No real respiration waveform test or hardware run performed. Python syntax checks pass.

Next: install in separate metrics_v05 folder; run full tests and publisher/viewer for 3–5 min at comfortable rest, with natural variation; retain BR quality/method/availability messages and packet counters, compare old/new on same windows. Capture raw respiration and independent reference for quantitative error, coverage, false acceptance, latency and motion assessment. Do not use in closed-loop control or research as a validated reference until separately validated. Device timestamp mapping, binary recording and annotated ECG benchmarks still pending.

Background: https://pmc.ncbi.nlm.nih.gov/articles/PMC7127106/ (periodic/spectral respiration estimators and limitations); https://pmc.ncbi.nlm.nih.gov/articles/PMC7570710/ (respiration monitoring review).

## 14. Revision 0.6 — local session recording and offline reanalysis

User reports v0.5 looks OK for now and wants to proceed. No new quantitative coverage, reference comparison, or v0.5 test log was supplied; do not claim the respiration availability target was achieved. Next priority selected from prior roadmap: record actual physiological signals before further estimator optimization, then address synchronization and independent validation.

Implementation: add optional `--record --label LABEL --record-dir ROOT` to `stream_zephyr_metrics.py`. Default remains streaming only. Label defaults to `bench`; recording directory defaults to `recordings/`; each session creates a unique UTC timestamped folder. Stop with Ctrl+C so the existing disable commands and Bluetooth cleanup execute. `zephyr_recording.py` writes the following:

- `rx.bin`: original received RFCOMM callback bytes, including acknowledgments, unknown frames, duplicates, invalid CRC/framing and fragments, before parser processing.
- `events.jsonl`: ordered event IDs, host monotonic elapsed time, raw RX offsets/lengths, host LSL callback timestamps, TX attempts and write results, published packet metadata, derived metric diagnostics and freshness inputs, shutdown event.
- `ZephyrECG.csv`, `ZephyrResp.csv`, `ZephyrRtoR.csv`, `ZephyrSummary.csv`, `ZephyrDerived.csv`: same decoded numeric values submitted to LSL, prior to float32 conversion. Native R-R sign retained; NaN retained. One row per sample; packet sequence, eight original device timestamp bytes (hex), sample index, approximate LSL timestamp reconstructed using the chunk's last-sample timestamp and nominal rate, and gap-before-packet flag on first sample. `host_elapsed_s` is the elapsed host time at the recording call (not individual acquisition time). Derived rows have no packet header. No gap interpolation. Disabled streams omitted.
- `manifest.json`: session label, device identity, active streams and schema/units, package versions, UTC start/end, timestamp caveat, final counts and status. `in_progress` until finalization, `stopped` or `stopped_with_warnings` on normal Ctrl+C, `error`/`interrupted` on handled failures. Manifest replacement uses a temporary file. Buffers flushed at regular two-second report intervals and shutdown; not fsync/crash-proof. A crash can leave partial archives. Recorder errors propagate, not silently ignored. No networking/upload by recorder. LSL behavior unchanged except explicitly timestamping derived samples in recording mode to archive the same timestamp. The waveform estimators and dashboard are byte-identical to v0.5.

Offline command (no sensor, Bluetooth, or LSL needed): `python replay_zephyr.py recordings/<session-folder> --output recordings/<session-folder>/recomputed_metrics.csv`. Reparse raw callbacks in their original order, validate framing/CRC counts and match accepted decoded packet payloads and reconstructed CSV samples/timestamps, feed the same gap flags into v0.5 buffers, recompute estimates on recorded metric update events with recorded freshness flags. Output new CSV only if requested (never overwrites). Reports derived differences rather than treating a changed estimator as corrupted raw data. Replay refuses unfinished/error sessions; raw files are retained for manual recovery. It is an offline reanalysis/consistency tool, not real-time LSL re-broadcast. Not cryptographic tamper detection, no actual LSL subscriber or clock mapping validation.

Validation: 24/24 software tests passed in the development environment with the historical ECG fixture temporarily available; private capture removed before distribution, so 23 pass and one skip expected on Mac. Five new archive tests: fragmented/coalesced packet round-trip, duplicate/missing/CRC handling and signed RR preservation; 66-second synthetic ECG/respiration archive with finite HR/BR/HRV and matching reanalysis; raw truncation rejection; changed decoded CSV rejection; incomplete session refusal and unique folders. Fake LSL outlet used for archive tests; no real hardware, disk-full, macOS throughput, real LSL subscriber, or crash recovery test. All Python files compile. No changes to `zephyr_metrics.py`, `zephyr_qrs.py`, `zephyr_resp.py`, or viewer (byte comparisons verified).

Mac test: extract v0.6 separately to `metrics_v06`, activate existing `.venv`, run `python -m unittest -v` (only tests in version folder), run `python -u stream_zephyr_metrics.py --record --label rest_baseline`, start unchanged dashboard in second terminal, acquire approximately 3–5 minutes at comfortable rest, stop publisher with Ctrl+C, and run offline replay on printed path. Check clean manifest status, raw and CSV row totals, checksum counters, gaps and derived differences. Session files are personal physiological data; do not commit recordings or share without consent; use a protected local folder, follow IRB rules for participant data. Next: packet device time decoding/clock mapping with offset, drift and uncertainty validation; multi-device XDF recording via LabRecorder; actual waveform benchmarks, endurance tests, independent reference and motion validation. Current CSV host times approximate packet arrival, not synchronized physiological acquisition time. Do not use for validated research or closed-loop control until independently validated.

## 15. Revision 0.7 — structural engineering release (package, CLI, tests, CI)

Goal: turn the folder-per-version layout into one installable, testable project without changing behavior. No estimator, threshold, protocol decoding, LSL schema or recording-format change. Details: `docs/MIGRATION_REPORT.md`, `docs/REPOSITORY_AUDIT.md`, `docs/LICENSE_AUDIT.md`.

Audit findings: `metrics_v06` is a complete superset of v04/v041/v05 (byte comparison; v0.4.1 respiration retained as `legacy_resp_metrics`, v0.3 as the baseline module). Upstream App-Zephyr files are unmodified and never imported. No physiological recordings exist in the working tree or git history. The public GitHub push (`ca709fc`) exposed the device address and serial (about 15 files), the owner's live readings in the log, and a mistyped commit email. No credentials. Environment verified: Apple Silicon Mac running an x86_64 Python 3.11.12 under Rosetta 2 (resolves the open question in §2). The repository is in an iCloud-synced Desktop: iCloud sets the hidden flag on files inside dot-folders (`.venv`), so Python ≥ 3.11.8 skips the editable-install `.pth` (reproduced), and the default `recordings/` would be uploaded to iCloud.

Implementation: package `zephyr` (`src/` layout, `pyproject.toml`, extras `macos`/`dev`).

- v0.6 code moved verbatim into `protocol`, `streaming`, `bluetooth_macos`, `processing/{qrs,respiration,metrics,baselines/v03}`, `recording`, `replay` and `dashboard`.
- CLI `zephyr discover|stream|dashboard|replay|validate`, also available as `python -m zephyr`.
- The device address now comes from `--address`, `ZEPHYR_ADDRESS` or a git-ignored `config.local.toml`; there is no hard-coded default. When not given, the serial is read from the paired device name (`BH <serial>`), which keeps v0.6 source IDs for the owner's unit.
- Deliberate differences: new manifests record `software_version` 0.7.0 (`format_version` still 1); one dashboard message string.
- v0.6 frozen in `reference/v0.6` as regression reference and fallback. v0.1–v0.2 scripts in `legacy/`, upstream in `upstream/`. v04/v041/v05 folders removed (kept in backup). Hard-coded identifiers replaced by env vars everywhere.
- This log: hardware identifiers and personal readings withheld (§10 note).

Offline validation (no hardware):

- Pre-change v0.6 baseline: 24 tests run, 23 passed, 1 skipped (private capture).
- v0.7: 38 tests, 37 passed, 1 skipped, 94 subtests. Same result on x86_64 Python 3.11.12 (editable install) and native arm64 Python 3.12.13 (wheel install). The frozen reference still passes 23 of 24, with 1 skip.
- Equivalence: AST identity of 42 moved definitions against v0.6, with only the two intended edits allowed. Exact output equality (NaN == NaN, no tolerance) on: random fragmented byte streams with corruption; 18 ECG signals (14 with finite HR); 20 respiration signals (14 finite); the v0.3 baselines; and the full publisher + recorder pipeline (identical `rx.bin`, events, CSVs and manifests). v0.7 replay verifies both v0.6- and v0.7-made archives.
- Mutation check: 4 one-character mutations, including the hardware-only keep-alive interval and the CRC polynomial, were all caught. Numeric comparisons alone missed the two threshold mutations, so the AST check is required.
- Metric update cost: about 11 ms (x86_64 under Rosetta) and 7 ms (arm64) per 1 s update, so not a constraint. The first run under Rosetta is slow (about 35 s for the suite) because of one-time translation.

Not validated: any v0.7 hardware run, real LSL transport, macOS throughput, accuracy. Hardware recording from v0.6 is still pending.

Mac acceptance for v0.7:

1. `pip install -e ".[macos,dev]"`, using a venv outside iCloud.
2. `python -m pytest`.
3. `zephyr discover`.
4. `zephyr stream --record --label rest_baseline --record-dir ~/ZephyrRecordings` for 3–5 min at rest, then Ctrl+C. Run `zephyr dashboard` in a second terminal.
5. `zephyr validate <session>`.

Confirm: four ACKs on enable and disable; source IDs the same as v0.6; manifest `stopped`; zero derived differences on replay. The v0.6 runner in `reference/v0.6` is the fallback.

Open decisions for the owner:

- Publishing plan: fresh history and recreated repository recommended; awaiting approval.
- Commit email.
- GPL version and copyright holder (check CU Boulder IP policy).
- Author name in `pyproject.toml` and `AUTHORS.md`.
- Whether the redacted personal readings stay out of the public log.
