# Changelog

Formal release history. Technical evidence, decisions and validation details are in [ZEPHYR_PROJECT_LOG.md](ZEPHYR_PROJECT_LOG.md).

## [0.7.0] - 2026-12-07: structural release

No change to signal processing, protocol decoding, LSL schemas or recording format.

### Added
- Installable package `zephyr` (`src/` layout) with `pyproject.toml`; optional extras `macos` (PyObjC IOBluetooth) and `dev` (pytest).
- CLI: `zephyr discover | stream | dashboard | replay | validate` (also `python -m zephyr`).
- Device configuration through `--address`/`--serial`, `ZEPHYR_ADDRESS`/`ZEPHYR_SERIAL`, or a git-ignored `config.local.toml`, with `config.example.toml` as a template. When no serial is given, the LSL source-ID serial is read from the paired device name.
- Tests for LSL stream definitions, configuration, the CLI and import isolation. Equivalence tests against the frozen v0.6 reference check AST identity of moved code and identical outputs on identical inputs.
- GitHub Actions CI: offline tests on Ubuntu and macOS.
- README, ACKNOWLEDGMENTS, AUTHORS, THIRD_PARTY_NOTICES, docs/ (audits, migration report, roadmap), `requirements-lock-macos.txt`.

### Changed
- v0.6 modules moved verbatim into the package: `protocol`, `streaming`, `bluetooth_macos`, `processing/{qrs,respiration,metrics}`, `processing/baselines/v03`, `recording`, `replay`, `dashboard`. Only import lines changed, plus the two items below.
- New recording manifests report `software_version` `0.7.0` instead of `0.6`. `format_version` stays 1, and v0.6 recordings replay unchanged.
- Dashboard "stream not found" message now refers to `zephyr stream`.
- Hard-coded device address and serial removed from all code, including `legacy/` and `reference/v0.6/` (now environment variables).
- Project log: hardware identifiers and the owner's personal physiological readings withheld from the public copy.

### Removed
- `metrics_v04/`, `metrics_v041/`, `metrics_v05/`: superseded. Their algorithms remain in v0.6/v0.7, and the folders remain in the pre-v0.7 backup.
- Upstream App-Zephyr files moved from the repository root to `upstream/` (unmodified).

## [0.6] - 2026-12-07
Local session recording (`rx.bin`, CSVs, manifest, events) and offline replay and verification.

## [0.5] - 2026-12-07
Respiration consensus estimator; v0.4.1 estimator kept as legacy.

## [0.4.1] - 2026-12-07
Respiration rejection diagnostics (no algorithm change).

## [0.4] - 2026-12-07
Adaptive two-view QRS detector; recent-R-R HR.

## [0.3] - 2026-12-07
Native signed R-R, selected summary stream, waveform-derived HR/HRV/BR, dashboard, offline tests.

## [0.2] - 2026-12-07
ECG + respiration publisher and viewer.

## [0.1] - 2026-12-04
Native IOBluetooth RFCOMM transport; raw ECG to LSL.
