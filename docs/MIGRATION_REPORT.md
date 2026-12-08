# v0.7 migration report (2026-12-07)

**Scope:** structural engineering release. Signal processing, protocol decoding, LSL schemas and the recording format are unchanged. This is shown by the tests in §3, not just asserted.

## 1. What moved where

| v0.6 (`metrics_v06/`) | v0.7 | Change |
|---|---|---|
| `stream_zephyr_metrics.py`: SPECS, SUMMARY_FIELDS, decode_*, crc8, command, Parser | `src/zephyr/protocol.py` | verbatim |
| `stream_zephyr_metrics.py`: Publisher | `src/zephyr/streaming.py` (+ `stream_schemas()`, extracted from `main()`) | verbatim |
| `stream_zephyr_metrics.py`: run() | `src/zephyr/bluetooth_macos.py` (+ `paired_devices()`, `device_serial()`, new) | verbatim |
| `stream_zephyr_metrics.py`: main() | `src/zephyr/cli.py` (`zephyr stream`) | same flow; address/serial from flag, env or config instead of hard-coded defaults |
| `zephyr_qrs.py`, `zephyr_resp.py`, `zephyr_metrics.py` | `src/zephyr/processing/{qrs,respiration,metrics}.py` | verbatim (2 import lines) |
| `zephyr_metrics_v03_baseline.py` | `src/zephyr/processing/baselines/v03.py` | byte-identical |
| `zephyr_recording.py` | `src/zephyr/recording.py` | `software_version` now `0.7.0` (was hard-coded `'0.6'`) |
| `replay_zephyr.py` | `src/zephyr/replay.py` (`zephyr replay` / `zephyr validate`) | imports only |
| `live_zephyr_metrics.py` | `src/zephyr/dashboard.py` (`zephyr dashboard`) | one error-message string |
| 5 test files (24 tests) | `tests/` | import lines and private-fixture path only |
| `metrics_v04/`, `metrics_v041/`, `metrics_v05/` | removed | superseded (see the repository audit); in backup |
| root bring-up scripts | `legacy/` | hard-coded address and serial → env vars |
| upstream App-Zephyr files | `upstream/` | unmodified |
| `metrics_v06/` | `reference/v0.6/` (frozen) | hard-coded address/serial defaults → env vars; duplicate log removed |

## 2. Behavioral differences (all deliberate)

1. Device address is required from `--address`, `ZEPHYR_ADDRESS` or `config.local.toml`; there is no hard-coded default. Invalid formats are rejected before Bluetooth is touched.
2. If `--serial` is not given, the LSL source-ID serial is read from the paired device name (`BH <serial>`). For your unit this yields the **same source IDs as v0.6**. Fallback: `ZEPHYR-<address without colons>`.
3. New manifests say `software_version: 0.7.0`. `format_version` is still 1, and v0.6 recordings replay unchanged (tested).
4. New: `zephyr discover` (lists paired devices; opens no connection).

No bugs were found that required a behavioral change, and no thresholds were touched. Observations are in §6.

## 3. Regression results

| Suite | Environment | Result |
|---|---|---|
| v0.6 baseline (before changes) | existing `.venv`, Python 3.11.12 x86_64 (Rosetta 2) | 24 run: 23 passed, 1 skipped (private capture), 1.8 s |
| v0.7 full suite | Python 3.11.12 x86_64, fresh venv, editable install | **37 passed, 1 skipped** (94 subtests), 4.8 s |
| v0.7 full suite | Python 3.12.13 **arm64 native**, non-editable wheel install | **37 passed, 1 skipped** (94 subtests), 2.9 s |
| frozen `reference/v0.6` after the identifier scrub | Python 3.11.12 | 24 run: 23 passed, 1 skipped |
| backup restore check | restored tarball, existing `.venv` | 24 run: 23 passed, 1 skipped |

The 38 tests:

- **24 ported v0.6 tests** (bodies unchanged). They cover command encoding, CRC, fragmented/coalesced reconstruction, R-R and summary V2/V3 decoding, gap/NaN/stall resets, synthetic ECG HR/HRV, polarity, HR tracking, rejection cases, respiration consensus/legacy/coverage, recording round-trip, duplicate/missing/CRC handling, truncation and edit detection, and incomplete-session refusal.
- **2 LSL stream-definition tests** (names, types, rates, labels, units, source IDs, `timestamp_method`).
- **7 config/CLI/import-isolation tests**, including that protocol, processing and replay import without pylsl, IOBluetooth or matplotlib.
- **5 v0.6 equivalence tests:**
  - **AST identity** of 42 moved definitions against `reference/v0.6`. Only the two listed intended edits are allowed.
  - **Exact output equality** (NaN == NaN), with no tolerance:
    - Parser and decoders on 5 random byte streams with garbage, ACK/NAK frames, bad CRCs, unsupported summary versions and random fragmentation.
    - QRS, HR and HRV on 18 ECG signals, 14 of them giving finite HR.
    - Respiration (consensus, legacy, v0.3) on 20 signals, 14 giving finite rates.
    - v03 baselines.
    - The full publisher + recorder pipeline (identical `rx.bin`, events, CSVs and manifests).
    - Replay results for both v0.6- and v0.7-made archives.

**Sensitivity check.** I applied four one-character mutations to the package: the QRS agreement threshold, the respiration agreement tolerance, the CRC polynomial, and the keep-alive interval in the hardware-only `run()` loop. The equivalence suite failed for every one. The numeric comparisons alone missed the two threshold mutations, because the synthetic inputs never land at those exact boundaries. That is why the AST check exists.

**Not shown by these tests:** anything about live Bluetooth, real LSL network transport, macOS throughput, or physiological accuracy. **No hardware validation is claimed for v0.7.** See §7.

## 4. Backups (verified)

Location: `~/Desktop/PhD/Zephyr_LSL/backups/2026-12-07_pre-v0.7/`

| File | Contents |
|---|---|
| `App-Zephyr-worktree.tar.gz` (180 MB) | the entire pre-migration folder: `.git`, untracked files, `.venv`, all `metrics_v0*`, the unredacted log |
| `app-zephyr-history.bundle` (47 MB) | all refs and commits (`git bundle --all`) |
| `ORIGINAL_HEAD.txt`, `ORIGINAL_COMMITS.txt`, `ORIGINAL_REMOTES.txt` | `ca709fccd7b51ef553160fe016b1da4e4270216a`, the 37-commit list, and the remotes |
| `SHA256SUMS.txt` | checksums of the bundle and tarball |

Verified: the bundle clones with all 37 commits at the recorded HEAD. The extracted tarball matches the live tree (`diff -rq`, excluding `.git`/`.venv`), and the v0.6 tests pass on the restored copy.

**Note:** the backup folder is inside the iCloud-synced Desktop. It contains the unredacted log, which includes your device identifiers and personal readings. It does not contain any recordings. Move it outside iCloud if that matters to you.

Restore:

```bash
cd ~/Desktop/PhD/Zephyr_LSL/backups/2026-12-07_pre-v0.7
shasum -a 256 -c SHA256SUMS.txt
tar -xzf App-Zephyr-worktree.tar.gz -C /some/empty/dir        # full original folder
git clone app-zephyr-history.bundle App-Zephyr-history        # history only
```

## 5. Publishing strategy

**Outcome (2026-12-07):** published as a fresh single-commit history to the new repository https://github.com/Dllamasm4412/zephyr_s. The commit is authored with the owner's GitHub noreply address. Only `main` and the `v0.7.0` tag were pushed. The inherited history stays local (backup bundle). The first repository should be deleted, because it still contains commit `ca709fc`. The comparison below records the reasoning.

**Current GitHub state:** public repository, about 20 minutes old, `main` = `ca709fc` (upstream history plus your code). 0 forks, stars, issues or releases. It currently exposes the items listed in [REPOSITORY_AUDIT.md](REPOSITORY_AUDIT.md#sensitive-information-already-public-on-github-commit-ca709fc).

| Option | Upstream authors shown as contributors | Removes public identifiers/health data | Risk |
|---|---|---|---|
| A. Keep history, push v0.7 on top | **yes** | **no**: still in history | none technically, but it fails both of your goals |
| B. Fresh single-commit history (force-push) | no | from the branch, yes; old commit **may stay reachable by SHA** on GitHub until garbage-collected | overwrites `main` (nothing of value there) |
| B′. Delete and recreate the GitHub repo, push fresh history | no | **yes, fully** | loses nothing (repo has no issues, stars or forks) |
| C. B + an archive branch of the old history on GitHub | **yes** (the archive re-exposes the old commits) | **no** | — |

**Recommendation: B′.** Create a fresh history and recreate the repository. Keep the inherited history **locally only** (the backup bundle, plus a local `archive/pre-v0.7` branch). Attribution and license obligations are met by `COPYING`, `ACKNOWLEDGMENTS.md`, `AUTHORS.md` and `upstream/NOTICE.md`, not by git history.

Steps. **Nothing below has been run; each one needs your approval.**

1. Make the GitHub repository private now (Settings → General → Danger Zone) to stop further exposure.
2. Set the commit email for this repository to an address verified on your GitHub account, ideally your GitHub *noreply* address:
   `git -C ~/Desktop/PhD/Zephyr_LSL/App-Zephyr-v0.7 config user.email "<verified address>"`
3. Build the fresh history from the reviewed migration branch:
   ```bash
   cd ~/Desktop/PhD/Zephyr_LSL/App-Zephyr-v0.7
   git checkout --orphan release/v0.7
   git commit -m "Zephyr BioHarness acquisition toolkit v0.7.0"   # one root commit, authored by you
   git tag v0.7.0
   ```
4. Delete the repository on GitHub (Settings → Danger Zone) and recreate it empty with the same name. Alternative, B: skip this step and force-push in step 5 with `--force-with-lease=main:ca709fc`.
5. Push **only** that branch and tag. Never use `--all` or `--mirror`, which would upload the local `.venv` checkpoint refs:
   ```bash
   git push origin release/v0.7:main v0.7.0
   ```
6. Locally: rename the old `main` to `archive/pre-v0.7`, make `release/v0.7` the new `main`, and remove the `upstream` remote if you no longer want to fetch from App-Zephyr.

## 6. Observations (no behavior changed)

- **Performance:** one complete 1-second metric update (60 s ECG and 45 s respiration windows) takes about 11 ms under the current x86_64 Python (Rosetta 2) and about 7 ms under native arm64 Python, both far inside the 1 s budget. The first run under Rosetta is much slower (about 35 s for the test suite) because of one-time binary translation and bytecode compilation. A native arm64 venv is optional; PyObjC IOBluetooth under arm64 has not been tested.
- **iCloud:** the repository and `.venv` are in an iCloud-synced Desktop. Editable installs break (hidden `.pth`), and the default `recordings/` folder would sync to iCloud. Both are documented in the README.
- **Replay coupling:** `replay` assumes the archived event order matches the publisher's packet order. That holds by construction in v0.6/v0.7, but it is something to keep in mind before changing `Publisher.feed`.
- `Publisher.feed` counts any `ValueError` from a valid-CRC packet as "unsupported summary". Today only summary packets can raise, because the parser enforces the other payload sizes. The counter name would become misleading if decoding changes.

## 7. Unresolved issues and pending hardware validation

**Hardware checks to run before relying on v0.7:**

```bash
zephyr discover
zephyr stream --record --label rest_baseline --record-dir ~/ZephyrRecordings     # 3–5 min at rest, Ctrl+C
zephyr dashboard                                                                 # second terminal
zephyr validate ~/ZephyrRecordings/<session>
```

Confirm:

- all four ACKs on enable and disable;
- source IDs the same as v0.6;
- manifest status `stopped`;
- replay reports zero derived differences.

That run also closes the v0.6 hardware-recording acceptance, which is still pending.

**Other open items:**

- v0.3–v0.6 acceptance items in the project log §7 remain unchecked.
- Device HRV definition and status-word-0 semantics are unconfirmed.
- Hardware part number and firmware version are not recorded.
- No quantitative respiration validation; no MIT-BIH benchmark; no clock mapping (see [ROADMAP.md](ROADMAP.md)).
- Owner decisions: GPL version and copyright holder (see [LICENSE_AUDIT.md](LICENSE_AUDIT.md) §5); author name in `pyproject.toml` and `AUTHORS.md`; whether the redacted personal readings should be restored to the public log.
- CI has been written but has not run yet; it runs on the first push.
