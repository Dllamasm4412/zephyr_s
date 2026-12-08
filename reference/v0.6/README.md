# Frozen v0.6 reference implementation

These are the v0.6 scripts as run on the Mac before the v0.7 restructuring. They serve as:

1. **The regression reference.** `tests/test_v06_equivalence.py` requires the v0.7 package to be AST-identical to these files and to produce identical outputs on identical inputs.
2. **A fallback** while the v0.7 CLI awaits its first hardware run.

The only change from the original v0.6 files: the hard-coded Bluetooth address and serial defaults in `stream_zephyr_metrics.py` were replaced by `ZEPHYR_ADDRESS` / `ZEPHYR_SERIAL` environment variables (address required). The algorithms are untouched.

```bash
cd reference/v0.6
python -m unittest -v                                     # 24 tests (1 skips without the private capture)
ZEPHYR_ADDRESS=XX:XX:XX:XX:XX:XX python -u stream_zephyr_metrics.py --record --label rest_baseline
python live_zephyr_metrics.py                              # second terminal
```

Planned removal: once v0.7 has passed a live hardware session that is checked with `zephyr validate`. The v0.4, v0.4.1 and v0.5 folders were removed in v0.7. All of their algorithms are still available here or in `zephyr.processing.baselines` / `legacy_resp_metrics`, and the folders themselves are in the pre-v0.7 backup.
