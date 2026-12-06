# Build times (for planning a release)

Measured on this machine (32 cores, 123 GB) across v1–v3. Most tools run on one thread, so a faster core helps and more
cores mostly do not, except for running several jobs side by side. Keep at least **80–100 GB free** on the root disk
when running parallel candidates, precheck, and K1–K11 (during v1 the disk filled and truncated outputs silently; during
v3 parallel runs hit 99 % before deleting superseded worktrees, old `design/runs/`, and raw ngspice waveforms).

## One pass of each step

| Step | Time | Measured on |
| --- | --- | --- |
| Chip candidate, all gates (`run.sh`) | 2.5–2.9 h | pt_rf v1-rf17, pt_wired v1w-8/9 & v3 s4 |
| &nbsp;&nbsp;abstract + place + lint | ~30–42 min | v1 ~30 min; v3 s4 ~42 min |
| &nbsp;&nbsp;preroute, route, stream | ~36–45 min | v1 ~45 min; v3 s4 ~36 min |
| &nbsp;&nbsp;LVS + supply / device checks | ~18–20 min | v3 s4 LVS ~7 min + checks ~11 min |
| &nbsp;&nbsp;KLayout DRC, antenna in parallel | ~75 min | DRC ~72 min, antenna ~19 min (`1119 s` on v3 rf s2) |
| Boot-path check (`verification/bootpath`: OpenRCX + 9 analog decks) | ~6–7 min | v3 `v3rel-rf-s2` (6.5 min), `v3rel-wired-s4` (5.7 min); ~45 min sequentially in v1 |
| Chip-killer audit suite (`integration/killers/` K1–K11, both chips) | ~1–1.5 h wall (parallel) | v2/v3: K1 `1.3–1.7 min`/chip, K2+K2IR `~10–15 min`/chip, K3 `~2–3 min`/chip, K4 `~8.5 min` (39 decks, 2 workers), K5 `~1 h`/chip, K6/K10 `~1–2 min`/chip, K8 `~15 s`, K9 `<2 s`, K11 `<1 min` |
| Release (`release.sh`: layout `chip_smoke` + fill + precheck 1.8.2) | ~3.3–4.1 h | v1–v3: layout `chip_smoke` ~18–20 min (extract 8.3 min + 3-cut negctl 7.6 min + sim 2.2 min), fill ~2–5 min, precheck ~3–3.8 h (PC_VER=182 default; v0–v2 used 1.8.1) |
| `verify_release.py` (`--baseline --write-ledger`), errata, GitHub release | < 15 min | pt_rf / pt_wired v1–v2 |
| Digital macro round (PnR + STA + GLS + DRC/LVS) | ~5–6 h | rounds 6–8 |
| Analog block fix (sim + layout + block checks) | hours to days | depends on the fix |

The critical path for one chip with nothing failing is candidate → release → verify: about 6 h. The boot-path check
and K1–K11 suite run beside the release.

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

## v3 (20 h budget, agreed scope in `spec/v3-plan.md`, `T0 = 2026-12-04T09:29Z`)

- **What ran before Hard Freeze (`T+7 h = 16:29Z`):**
  - Precheck 1.8.2 (`PC_VER=182`, PDK `90e033ba`) validated on both v2 baselines (`0` violations).
  - Full K1–K11 chip-killer baseline audit completed across both chips (caught real K2 P0 PDN hooks on `lo_txbuf`/`qvco`/`ctle`, fixed in `s2`/`s4`; caught 13,867 pad-opening dummies in Track 2 dense refill -> Track 2 NO-GO).
  - Track 4 (`INT-41` explicit 194-row `risk_ids` + fallback removal, 10 K7 ghost-errata closures, `TIM-40` bring-up sequence, `PDN-19` Option a) and Track 5 (`atb_pad` `ESD-08` + `iso_clamp`/`iso_clamp_x4` `PDN-19`, Rule-3 ACKed) landed on `main`.
  - Track 3 (drawn straps / wider `HOOKMC`) went NO-GO after `HSRX_N` signal shorts and `pt_rf` band misses.
  - Safe candidates frozen: `pt_rf = s2` (`eff69f7b`, all K2 P0 fixes, v2 `atb_pad`/`iso_clamp_x4`, passes route band), `pt_wired = s4` (`6173243a`, all K2 P0 fixes + native Track 5 cells, LVS `0`, band PASS, XOR `0/0/0`).
- **Published:** `pt_rf-v3` = rf s8 (GDS `47289a7b`) and `pt_wired-v3` = wired s5e (GDS `cad1e588`), both `2026-12-05T10:21Z`, about T+24.9 h: roughly 4.9 h over the 20 h budget (rebuild cycles for antenna/stale data/SPI, then ~3.3 h precheck each). The s2/s4 freeze candidates were voided (stale shared-checkout cells; wired `pad_wirepad` PAD-18 regression caught by K3) and replaced by native rebuilds after antenna and SPI-coupling fixes. Per-track results in the Outcome section of `spec/v3-plan.md`.
- **Lessons:**
  - **Pin/outline parity is not sufficient for post-route GDS swapping (`copy_tree`):** top-level routing crosses over internal M3/M4 cell geometry, so swapping a redesigned cell into an already-routed chip breaks LVS. Always re-place/re-route natively (e.g., `s4`) and gate with LVS by name, `route_rc_gate`, and per-cell XOR.
  - **`route_gate.py` checks PDN shorts only**, missing non-PDN signal shorts (`HSRX_N`, caught by LVS by name). Always wait for LVS by name before treating a routed candidate as clean, and extend `route_gate.py` to flag signal shorts in v4.
  - **Budget disk headroom for parallel runs:** delete raw ngspice decks, superseded worktrees, and intermediate LibreLane `design/runs/` promptly so root stays above `~80 GB` free.

## v4 (20 h budget, agreed scope in `spec/v4-plan.md`, `T0 = 2026-12-05T19:48Z`)

- **pt_wired v4 = v4a3-wired** (GDS `b09143bf`): release bundle READY about T+12 h; one release run relaunched because it was started from the shared checkout with the old `release.sh` (wrong fill keep-out set).
- **pt_rf v4 = v4a8-rf** (GDS `51907e38`): READY at `2026-12-06T17:56Z`, about T+22 h. Five rf candidates (v4a4 to v4a8) after the freeze: LO-16's larger `lo_txbuf` supply pins needed three assembly fixes (strap width cap, same-net BAR pin merge, M5 notch fill), each found by a full build; one candidate launched without `KH_CONN=1`. Precheck KLayout DRC on the rf GDS took 2 h 22 min.
- **Lessons:**
  - A block whose pins change (even inside a frozen outline) needs a placement-plus-route trial before the freeze, not after.
  - Run `release.sh` and `signoff.sh` from the build's own worktree; make the build flags defaults rather than environment variables.
  - Run `signoff.sh` in parallel with precheck only while `verify_release.py` still requires a passing `signoff.json`.
