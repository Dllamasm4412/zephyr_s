# Repository audit (pre-v0.7 state, 2026-12-07)

The state of the repository before restructuring, as inspected. Hardware identifiers are not reproduced here.

## Git state

| Item | Finding |
|---|---|
| Branches | Local `main` (`ca709fc`). Remotes: `origin` = the owner's first GitHub repository (`main` only; since replaced); `upstream` = labstreaminglayer/App-Zephyr (`4eba3d0`). No tags. |
| History | 37 commits: 36 upstream (Christian Kothe, Sean Mullen, Christopher-Yang; 2020–2021) and 1 owner commit (`ca709fc`) adding all project code. |
| First GitHub repository | **Public**, created 2026-12-08 01:32 UTC, pushed the same minute. 0 forks, 0 stars, 0 issues, no releases. Only branch `main`. Nothing collaborative to preserve. |
| Owner commit identity | Author email recorded as `…@gmail.com.com` (doubled TLD, a typo), so GitHub cannot link the commit to the owner's account. |
| Local-only refs | `refs/agents/…/checkpoints/turn/0-9`, created automatically by the editor's agent integration. They contain **6,143 `.venv` files** and were **never pushed**. Risk: `git push --all` or `--mirror` would upload them, so avoid those flags. |

## File inventory and classification

| Category | Files | Notes |
|---|---|---|
| 1. Original App-Zephyr | `core/*.py`, `main.py`, `run.sh`, `run.cmd`, `conda-environment.yml`, `README.md`, `COPYING` | Unmodified. Not imported by any project code. PyBluez/conda launcher did not work on this Mac. |
| 2. Modified upstream files | none | No upstream file was edited. |
| 3. New project code | `metrics_v06/*` (latest), the root bring-up scripts | v06 is a complete superset: every v04/v041/v05 module or test is byte-identical in v06 or superseded there (v0.4.1 respiration lives on as `legacy_resp_metrics`; v0.3 as `zephyr_metrics_v03_baseline`). |
| 4. Legacy experimental scripts | `test_native_bluetooth.py`, `test_rfcomm.py`, `test_ecg.py`, `ecg_lsl.py`, `stream_ecg.py`, `test_lsl.py`, `live_ecg.py`, `stream_ecg_resp.py`, `live_ecg_resp.py` | v0.1–v0.2 stages B–F |
| 5. Duplicate implementations | `metrics_v04`, `metrics_v041`, `metrics_v05`; 5 copies of `ZEPHYR_PROJECT_LOG.md` (root == v06 copy; others are older revisions) | |
| 6. Generated artifacts | `.venv/` (254 MB), `__pycache__/`, `*.pyc` in v04/v041/v05 | Untracked, not pushed |
| 7. Physiological recordings | **None in the working tree or history.** The historical ECG capture used by one test (`Pasted text(1).txt`) was never in the repository. | |
| 8. Required documentation | `ZEPHYR_PROJECT_LOG.md` (root, revision 0.6, same as the v06 copy) | |

## Sensitive information exposed by the first push (commit `ca709fc`, since withdrawn)

| What | Where (paths in `ca709fc`) | Severity |
|---|---|---|
| Device Bluetooth address | `stream_ecg.py`, `stream_ecg_resp.py`, `test_ecg.py`, `test_native_bluetooth.py`, `test_rfcomm.py`, `metrics_v0{4,41,5,6}/stream_zephyr_metrics.py` (argparse default), all 5 `ZEPHYR_PROJECT_LOG.md` copies (§2) | Low–moderate: identifies one physical device and links it to the owner |
| Device serial number | `ecg_lsl.py` (LSL source ID), `stream_ecg_resp.py`, all `stream_zephyr_metrics.py`, all log copies | Low–moderate |
| Owner's own physiological readings (HR, BR, device HRV, RMSSD, SDNN, R-R range, with date and time) | `ZEPHYR_PROJECT_LOG.md` §11–12 and its v041/v05/v06 copies | Personal health data: low clinical sensitivity, but personal |
| Owner email (mistyped) | commit metadata of `ca709fc` | Low |
| Credentials, API keys, participant data, recordings, personal absolute paths | **none found** | — |

Remediation options and the recommended plan are in [MIGRATION_REPORT.md](MIGRATION_REPORT.md#publishing-strategy). None of them has been executed.

## Tests (baseline)

`metrics_v06`, existing `.venv` (Python 3.11.12, x86_64 under Rosetta 2 on Apple Silicon): **24 tests, 23 passed, 1 skipped** (private historical capture absent), 1.8 s. Matches the expectation in the project log.

## Dependencies (validated environment)

numpy 2.4.6, scipy 1.17.1, pylsl 1.19.1, matplotlib 3.11.2, pyobjc-framework-IOBluetooth 13.1. Also installed but used only by upstream: cbitstruct 1.2.1, pyserial 3.5. Licenses are in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
