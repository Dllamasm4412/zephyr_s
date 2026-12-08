# Acknowledgments

## Origin: App-Zephyr

This project began as a clone of **App-Zephyr** (https://github.com/labstreaminglayer/App-Zephyr), the Lab Streaming Layer application for the Zephyr BioHarness.

> Copyright (C) 2020-2021 Syntrogi Inc. dba Intheon.
> This open-source LSL application was developed and is maintained by Intheon (www.intheon.io).
> This work was funded by the Army Research Laboratory under Cooperative Agreement Number W911NF-10-2-0022.

App-Zephyr is distributed under the GNU General Public License, version 2 ([COPYING](COPYING)). Its original source files are kept, unmodified, in [`upstream/`](upstream/) together with their README. That code is not imported by this package.

### What this project took from App-Zephyr

- **Protocol knowledge:** message IDs, payload sizes, the frame layout (STX/ID/length/payload/CRC/ETX-ACK-NAK), the CRC-8 polynomial, the 10-bit packed waveform layout, summary-packet byte offsets for versions 2 and 3, the summary interval command, and the lifesign command. These were read from `upstream/core/protocol.py`, `upstream/core/interface.py` and `upstream/core/utilities.py`. `zephyr/protocol.py` re-implements them. Its CRC-8 routine is functionally the same bitwise loop as App-Zephyr's `crc8_slow`.
- **LSL conventions:** the stream names `ZephyrECG`, `ZephyrResp`, `ZephyrRtoR` and `ZephyrSummary`, stream types, channel metadata layout, and `<serial>-<suffix>` source IDs follow App-Zephyr's `main.py`.

Because of these links, this repository is treated as a derivative work and stays under the GPL v2 (see [docs/LICENSE_AUDIT.md](docs/LICENSE_AUDIT.md)).

## Developed in this project (v0.1–v0.7)

- **macOS transport:** a native IOBluetooth/RFCOMM session through PyObjC, replacing App-Zephyr's PyBluez transport, which did not work on current macOS. It covers SDP discovery of the Serial Port service, RFCOMM channel setup, command acknowledgment handling, keep-alive, and graceful stream disable and close.
- **Acquisition pipeline:** streaming parser for fragmented and coalesced frames, sequence-based missing/duplicate detection, stall handling, native signed R-R stream, and a selected 10-channel summary stream with conservative quality-flag handling.
- **Signal processing:** two-view adaptive QRS detector, HR from recent R-R intervals, 60 s RMSSD/SDNN, respiration consensus estimator (peak/trough, autocorrelation, spectrum), legacy estimators kept as baselines, and availability diagnostics.
- **Visualization:** live dashboard that shows raw waveforms, computed metrics and device-reported metrics separately.
- **Recording and replay (v0.6):** raw RFCOMM archive, decoded CSVs, manifest, event log, offline packet reconstruction, integrity verification and metric recomputation.
- **v0.7:** installable package, CLI, configuration without hard-coded device identifiers, offline test suite with v0.6 equivalence checks, CI, and documentation.

Method references (Pan & Tompkins 1985; respiration-estimation reviews) are cited in [ZEPHYR_PROJECT_LOG.md](ZEPHYR_PROJECT_LOG.md). No code from those works is included.
