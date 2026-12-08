# License and provenance audit (v0.7, 2026-12-07)

This is an engineering audit, not legal advice. Where the facts below are uncertain, the conservative option is recommended.

## 1. What the upstream project actually declares

| Item | Finding |
|---|---|
| `COPYING` | Full text of the **GNU GPL, Version 2, June 1991** (339 lines; SHA-256 `2a6eb322…86bc79`). Unmodified in this repository. |
| Version statement | **None.** No source file and no README text says "version 2 only" or "or (at your option) any later version". |
| Per-file notices | **None.** No upstream source file has a copyright or license header. |
| Copyright statement | `README.md` only: "Copyright (C) 2020-2021 Syntrogi Inc. dba Intheon." Also states funding by the Army Research Laboratory (W911NF-10-2-0022). |
| Upstream contributors (git) | Christian Kothe (most commits), Sean Mullen, Christopher-Yang. |

**Version ambiguity.** GPLv2 §9 says that if the Program "does not specify a version number of this License, you may choose any version ever published". Upstream ships the v2 text but no version statement. Some would read shipping the v2 text as specifying v2; others would say no version was specified. The ambiguity can't be resolved from the repository. **Conservative reading:** treat upstream as GPL-2.0 and do not rely on "or later".

## 2. Provenance of the current code

| Code | Origin | Classification |
|---|---|---|
| `upstream/**` | App-Zephyr, unmodified | Original upstream code (GPL-2.0) |
| `src/zephyr/protocol.py` | Written for v0.3–v0.6, then moved verbatim. Message IDs, payload sizes, frame layout, CRC polynomial, packing and summary offsets were taken from `upstream/core/protocol.py`, `interface.py` and `utilities.py`, which the project log cites as sources. `crc8` is functionally the same bit loop as upstream `crc8_slow`. | **Derived / informed by upstream.** New expression (no enums, classes or lookup tables; different parser), but not a clean-room implementation. |
| `src/zephyr/streaming.py` | New Publisher. Stream names, types, channel metadata layout and `<serial>-<suffix>` source IDs follow upstream `main.py`. The summary schema is a new 10-channel subset. | Mostly new; follows upstream LSL conventions |
| `src/zephyr/bluetooth_macos.py` | New IOBluetooth/PyObjC transport. Upstream used PyBluez sockets. | New |
| `src/zephyr/processing/**` | New algorithms (QRS detector, HR/HRV, respiration consensus, v0.3 baselines). Method inspiration: Pan–Tompkins (1985) and the literature cited in the log. No third-party code. | New |
| `src/zephyr/recording.py`, `replay.py`, `dashboard.py`, `cli.py`, `config.py` | New | New |
| `legacy/**`, `reference/v0.6/**` | Earlier versions of this project's own code | New (same provenance as above) |

Protocol facts (byte offsets, IDs, scale factors) are functional information. Generally, it is the *expression* in code that is protected, not the facts. The code here, however, was written while consulting upstream source, and some small routines closely mirror it. Whether the result is legally a "derivative work" can't be settled by this audit.

## 3. Decision taken in v0.7 (no license change)

- The repository **stays under the GPL v2**. `COPYING` is kept unchanged at the root.
- Attribution is recorded in `ACKNOWLEDGMENTS.md`, `AUTHORS.md`, `THIRD_PARTY_NOTICES.md`, `upstream/NOTICE.md` and the README.
- Upstream files are kept unmodified in `upstream/`, so GPLv2 §2(a) (modified files must say so) is not triggered for them.
- `pyproject.toml` uses `license-files = ["COPYING"]` and **no SPDX expression**, because choosing `GPL-2.0-only` or `GPL-2.0-or-later` is the owner's decision (see §5).
- **Dropping upstream's git history does not remove any obligation**, and none is breached by doing so. The GPL requires the license text and copyright notices to be preserved, not the commit history. Upstream's history remains public in its own repository and in the owner's local backup bundle.

## 4. Dependencies

All runtime dependencies are permissive (MIT, BSD-3-Clause, the PSF-based Matplotlib license, MIT-CMU, Apache-2.0-OR-BSD-2-Clause) and compatible with GPLv2 distribution. None is vendored. Apple IOBluetooth is a system library reached through PyObjC (MIT). Details are in `THIRD_PARTY_NOTICES.md`. Upstream-only dependencies (`cbitstruct`, MPL-2.0; `pyserial`, BSD) are not used by the package. No compatibility concerns were found.

## 5. Open decisions for the owner (recommendations)

1. **University IP policy first.** Software written during PhD research may fall under the University of Colorado's intellectual property policy and any grant terms. Confirm with your advisor or CU Boulder Venture Partners **before** asserting personal copyright or choosing license terms beyond the inherited GPL.
2. **GPL version.** Recommended: distribute the repository as GPL-2.0, as now. Optionally mark *your own* new files "GPL-2.0-or-later", which stays compatible with v2-only upstream material. Do **not** declare the whole repository "or later" on the strength of upstream's unspecified version.
3. **Copyright headers.** Once 1–2 are settled, add a short header to each `src/zephyr` file: `Copyright (C) <year> <owner or institution>`, `SPDX-License-Identifier: GPL-2.0-...`, plus for `protocol.py` the line "Protocol definitions informed by App-Zephyr, Copyright (C) 2020-2021 Syntrogi Inc. dba Intheon".
4. **Permissive relicensing (MIT/BSD/Apache) is not recommended** on the current code base. It would require a documented clean-room re-implementation of `protocol.py` from the vendor's published BioHarness Bluetooth communications specification, without reference to upstream code, or written permission from Intheon.
