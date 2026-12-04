# Build times (for planning a release)

Measured on this machine (32 cores, 123 GB) during v1. Most tools run on one thread, so a faster core helps and more
cores mostly do not, except for running several jobs side by side. Keep at least ~50 GB free on the root disk: when
it filled during v1, outputs were truncated without an error.

## One pass of each step

| Step | Time | Measured on |
| --- | --- | --- |
| Chip candidate, all gates (`run.sh`) | 2.5–2.7 h | pt_rf v1-rf17, pt_wired v1w-8 / v1w-9 |
| &nbsp;&nbsp;abstract + place + lint | ~30 min | |
| &nbsp;&nbsp;preroute, route, stream | ~45 min | |
| &nbsp;&nbsp;LVS + supply / device checks | ~20 min | |
| &nbsp;&nbsp;KLayout DRC, antenna in parallel | ~75 min | DRC ~72 min, antenna ~18 min |
| Boot-path check (dead-chip rule 1: extraction + 9 analog decks) | ~45 min | `verification/bootpath`, v1w-9 |
| Release (`release.sh`: chip_smoke + fill + precheck 1.8.1) | ~3.3 h | pt_rf v1: chip_smoke ~10 min, fill ~2 min, precheck ~3.2 h; pt_wired v1: 4.1 h total |
| `verify_release.py`, errata, GitHub release | < 15 min | pt_rf v1 |
| Digital macro round (PnR + STA + GLS + DRC/LVS) | ~5–6 h | rounds 6–8 |
| Analog block fix (sim + layout + block checks) | hours to days | depends on the fix |

The critical path for one chip with nothing failing is candidate → release → verify: about 6 h. The boot-path check
runs beside the release.

## How often steps repeated in v1

| | pt_rf | pt_wired |
| --- | --- | --- |
| Full candidate builds | 4 (rf14, rf15, rf16p placement-only, rf17) | 10 started (v1w-4/5, c1–c3, v1w-6 to v1w-11); 6 ran to the end |
| What sent a build round again | split VDD_LO; floating decap rails | missing ATB leaf; dropped decap cell; antenna (twice); TERM_VCM strap (66 Ω, then a VSS short, then a strap lint fail) |
| Release runs | 1 | 2 (one stopped for TERM_VCM); final run 4.1 h (precheck antenna 1.6 h + DRC 2.3 h) |
| Digital macro rounds | 6 | 8 |

Each failed candidate costs a full 2.5–3 h build. Most failures were found late (LVS, antenna, the v0 diff), so the
fix landed only after a whole run.

## Planning a release

- **Floor (nothing fails, no macro change):** ~6 h per chip; both chips in parallel.
- **Small scope (one or two block swaps, no new floorplan work):** ~12–18 h, allowing two candidate loops.
- **v1-sized scope (macro re-harden, several block reworks, PDN changes):** pt_rf took ~1.5 days from the agreed
  plan to its GitHub release; pt_wired took about one day more (measured: released 2026-12-03, ~1 day after pt_rf). Most of that was repeated candidate loops, not
  single steps.

Cheap early checks cut loops the most. v1 added block sources, per-rail decap, unplaced cells and drawn-strap
resistance, which fail in minutes at placement instead of at LVS or antenna hours later. Whenever a late gate catches
something, add an early check for it.

## v2 (20 h budget, agreed scope in `spec/v2-plan.md`)

- **pt_rf v2:** published at T+18.2 h; inside the budget.
- **pt_wired v2:** about T+23.4 h, roughly 3.4 h over. Two things caused it:
  - Track A (strap/NDR widening) never converged in detailed routing (>17 h, still diverging) and was dropped.
  - The release precheck caught 159 DCF.11a errors from the new fill keep-outs, which cost one more release run (~4 h).
- **What saved the schedule:** building candidates from clean main *without* the risky track while it was still being tried. Do this by default: start a "safe" candidate right after the freeze, never behind an unproven track.
- **Lessons:**
  - A new routing mechanism needs a quick route trial on a small region before a full chip run. Full-chip detailed routing is the slowest and least predictable step.
  - Fill and keep-out changes need the official precheck DRC deck (not only density) on a v1 layout before landing.
