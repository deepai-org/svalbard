# Build times (for planning a release)

Measured on this machine (32 cores, 123 GB) during v1. Most tools run on one thread, so a faster core helps and more
cores mostly do not, except for running several jobs side by side. Root disk: keep at least ~50 GB free; a full
disk truncates outputs without an error.

## One pass of each step

| Step | Time | Notes |
| --- | --- | --- |
| Chip candidate, all gates (`run.sh`) | ~2.7 h | abstract + place ~20 min, preroute ~15, route ~15, LVS ~15, KLayout DRC ~72, antenna ~18 (pt_rf v1-rf17) |
| Release (`release.sh`: fill + precheck 1.8.1) | ~3.3 h | fill ~4 min, the rest is precheck |
| Release check, errata, GitHub release | < 30 min | |
| Digital macro re-harden (PnR + STA + GLS + DRC/LVS) | ~5–6 h | per round |
| Analog block fix (sim + layout + block DRC/LVS) | hours to days | depends entirely on the fix |

## What a release really costs

The steps above repeat. A candidate that fails a gate is fixed and rerun from the start, a macro round can be
rejected, and a block fix can need several layout passes. In v1, each chip needed 3–4 full candidate runs and the
macro needed 8 rounds. The number of repeats is the hard part to predict; it grows with how much the scope touches
the floorplan, the macro and the always-on domain.

- **Floor (nothing fails, no macro change):** one candidate + release ≈ 6 h per chip; both chips in parallel.
- **Small scope (one or two block swaps, no new floorplan work):** ~12–18 h, allowing two candidate loops.
- **v1-sized scope (macro re-harden, several block reworks, PDN changes):** about 2 days, mostly repeated loops.

Cheap early checks (block sources, place lint, per-rail decap, unplaced cells) fail in minutes instead of at LVS an
hour later. Adding one whenever a late gate catches something is the best way to cut repeats.
