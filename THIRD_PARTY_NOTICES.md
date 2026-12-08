# Third-party notices

## Included in this repository

| Component | Location | License |
|---|---|---|
| App-Zephyr, © 2020-2021 Syntrogi Inc. dba Intheon | `upstream/` (unmodified); protocol knowledge used in `src/zephyr/protocol.py` | GPL-2.0 ([COPYING](COPYING)) |

## Runtime dependencies (installed by pip, not vendored)

Licenses as declared in the package metadata of the validated environment (2026-12-07):

| Package | Version tested | License | Used for |
|---|---|---|---|
| numpy | 2.4.6 | BSD-3-Clause (plus bundled permissive licenses) | arrays |
| scipy | 1.17.1 | BSD-3-Clause | filtering, peaks, periodogram |
| pylsl | 1.19.1 (1.20.1 also installs) | MIT | LSL outlets and inlets (bundles liblsl, MIT) |
| matplotlib | 3.11.2 | Matplotlib License (PSF-based, BSD-compatible) | dashboard |
| pyobjc-framework-IOBluetooth, pyobjc-framework-Cocoa, pyobjc-core | 13.1 | MIT | macOS Bluetooth (optional `macos` extra) |
| pytest | 9.2.0 | MIT | tests (optional `dev` extra) |

Matplotlib's own dependencies (contourpy, cycler, fonttools, kiwisolver, packaging, pillow, pyparsing, python-dateutil) are also BSD-, MIT-, MIT-CMU- or Apache-2.0-OR-BSD-2-Clause-licensed.

All of these are permissive licenses compatible with distributing this project under the GPL v2. None are copied into the repository. Apple's IOBluetooth framework is a system framework, accessed at run time through PyObjC.

`upstream/` code additionally used `cbitstruct` (MPL-2.0) and `pyserial` (BSD), but this package does not depend on them.
