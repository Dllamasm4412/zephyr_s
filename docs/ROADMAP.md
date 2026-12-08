# Roadmap (documented, not implemented)

Order reflects dependencies, not commitment. **None of these is solved.** In particular, synchronization: current LSL and CSV timestamps are host packet-arrival approximations (the last sample of each chunk, back-filled at the nominal rate). They can carry modality-dependent offsets and jitter from Bluetooth buffering and different packet periods (ECG 252 ms, respiration and R-R 1008 ms, summary 1 s).

| # | Stage | Notes / acceptance idea |
|---|---|---|
| 1 | Hardware timestamp decoding | Decode the 8 device-time bytes already archived per packet. Establish whether they mark the first or last sample, and their resolution and rollover. |
| 2 | Common device clock reconstruction | One device timeline for all packet types, from sequence numbers, nominal rates and device stamps. Verify on recorded `rx.bin`. |
| 3 | Bluetooth latency characterization | Distribution of host arrival minus device time per packet type. Effects of load, distance, sleep/wake and macOS power state. |
| 4 | Clock offset and drift correction | Online and offline mapping from device time to LSL time, with uncertainty. Report residuals, not just a fit. |
| 5 | Multidevice synchronization through LSL | Validate against a shared reference event (for example an ECG artifact or physical tap seen by EEG/PPG), not only against the LSL clock. |
| 6 | XDF recording | Through LabRecorder, alongside, not instead of, the raw `rx.bin` archive. |
| 7 | Accelerometer acquisition | Raw accelerometer stream plus motion and quality features. Check Bluetooth bandwidth with all streams enabled. |
| 8 | ECG benchmarking (MIT-BIH) | One-to-one beat matching, sensitivity, PPV, timing MAE, HR error and coverage. WFDB XQRS as the comparison detector. Held-out records if anything is tuned. |
| 9 | ECG noise robustness | MIT-BIH Noise Stress Test Database at graded SNRs. |
| 10 | Independent respiration reference | For example a nasal thermistor/pressure sensor or a respiratory belt. Error, coverage, false acceptance and latency; paced-breathing protocol. |
| 11 | Long-duration reliability | Multi-hour sessions covering packet loss, reconnects, battery, memory/CPU, and recorder integrity after interruption. |
| 12 | EEG and PPG integration | After stages 1–5. Alignment claims require measured offsets. |
| 13 | Closed-loop regulation integration | Only after independent validation (stages 8–11) and documented latency. Must also comply with the study protocol and IRB. |
