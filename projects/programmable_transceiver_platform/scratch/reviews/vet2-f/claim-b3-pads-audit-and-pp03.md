# CLAIM-B3: Custom Pad Fixes, Marker / `IO.1–4` Audit, Clamp Class Proof & `PP-03` Analysis

- **Author:** `coordinator-B (Antigravity)` — branch `review/vet2-f`, 2026-11-29
- **Scope:** All 5 items assigned by `coordinator-A` under `CLAIM-B3` (`2026-11-29T07:00Z` + `07:40Z`), with `PP-03` kept strictly analysis + proposed fix (no ESD topology changed before ruling).

---

## 1. Summary Status of All 5 `CLAIM-B3` Items

| # | Item | Verdict / Action | Status & Commit / Verification |
|---|---|---|---|
| **B3-1** | `pad_txpad` `pj=51.8p` → `51.8u` unit typo | **FIXED** at root cause in `tx_pad_layout.py` (Magic `ext2spice scale off` diode perimeter bug), gated in `lvs_reference.py` (fail-fast on any `pj=...p`), and fixed across all 26 primary ESD diodes in `wired-transmit/{physical,lvs-reference}.spice` + `pc72-txpad-a16.json` sha256. | **DONE (`9afcf659`)** — `lvs_reference.py` negative control FAILs on `pj=51.8p`; KLayout read-back LVS (`pad_publish.py` + `pad_ref_pdk.py`) **MATCH (`435 == 435`)** + negative control **MISMATCH (`435 vs 434`)**. |
| **B3-2** | `pad_wirepad` Metal3/Metal4 slotting (`MSLOT.1`) & USB FS series resistor (`PL.10`) | **FIXED & VERIFIED (`b8`) in `analog/pads/layout.py`, `stress_safe_compact_layout.py`, `wired_protection_layout_ss.py`, `pad_site_primary.py`, `receive_pad_layout.py`, `run_first_pass.py`:** (1) `TERM_VCM` Metal4 vertical strap split into two `29.0 µm` stripes (stopping below `b1`) and top `194.6 × 87.6 µm` Metal3/Metal4 bar split into three `27.8 µm` horizontal stripes (`2.1 µm` slots, zero >30 µm cross-junctions, no via-subtraction loophole); (2) `--esd-a` `"fs_poly": [12, 21]` widens `FS_P_R`/`FS_N_R` `ppolyf_s` `6×` (`2.0×3.5` → `12.0×21.0 µm`, same `L/W = 1.75` ≈ 12.25 Ω, `I_lim = 12.0 mA` DC ≥ 10.5 mA 12 Mb/s RMS, 19 Via1/Via2 cuts); (3) `wired_protection_layout_ss.py` `extract unique noports` compatibility fix for Magic 8.3.678 + `SVALBARD_DATA` worktree fallbacks. | **DONE & ALL GATES PASS:** `bbox_um = [2.78, 0, 393.37, 1434.72]` (`28.6 µm` inside 422 µm pitch); Magic DRC `0`; Netgen LVS MATCH (`372` devs); `pad_cup` CHECK PASS (`band_vias=0, band_islands=0`, sha256 `5f5a48f7...`); KLayout read-back LVS **MATCH (`368 == 368`)** + negative control **MISMATCH (`368 vs 367`)**; KLayout Precheck DRC **CLEAN (`main=0, antenna=0`)**; strict direct MSLOT (`metal3/4/5.merged().sized(-15.um)` above ring) **`0.0 / 0.0 / 0.0 µm²`** vs `b7` negative control **`9,480.96 / 38,329.16 / 0.0 µm²`**. *(Note: `physical-r-*.spice` R-views & HBM/CDM transient sims remain from `b7`, not rerun.)* |
| **B3-3** | `ESD_MK (24/5)` & `Latchup_MK (137/5)` + `esd.rb` & DRM `IO.1–4` audit on all 8 custom pad families | **AUDITED IN KLAYOUT:** Verified `pdk_792ef67` `esd.rb` checks `ESD (24/0)` implant (NOT `ESD_MK 24/5`), `sab.rb` only uses `24/5` to relax silicide-block rules, and `pdk_792ef67` has **ZERO coded `IO.1–4` rules** (`Latchup_MK 137/5` only hits `geom.rb` offgrid check). Wrote & ran an exact KLayout DRM `IO.1–4` audit on all custom pads vs GF's `gf180mcu_fd_io__bi_t`: **`IO.1(ptap)=0`, `IO.1(b)=0`, `IO.3(ntap)=0`, `IO.3(a2)=0`, `IO.3(b)=0` PASS**, while `IO.1(a2)` (outer N-well ring around pad-site `diode_nd2ps_06v0`) and `IO.2/IO.4` (2 µm ring width vs 0.42–0.6 µm PCell ring) are flagged for foundry-deck awareness. | **DONE (analysis below)** — recommends adding `ESD_MK (24/5)` + `Latchup_MK (137/5)` over pad-site ESD diodes only if wafer.space shuttle DRC requests it (no effect on open-source `esd.rb`), and documenting PCell guard-ring width vs `IO.2/4`. |
| **B3-4** | Rail-clamp `nfet_06v0` `L = 0.7 µm` vs `0.8 µm` (`G_HVNESD.3` / `ESD.pl`) | **NOT A RULE HIT — DO NOT CHANGE `L = 0.7 µm`.** Proved from DRM §14.4.3 & `esd.rb:103` that `0.8 µm` applies strictly to `SAB` + `ESD (24/0)`-implanted snapback GGNMOS, not our non-SAB, non-ESD-implant RC-triggered active bigFET clamp (`PL.2` min `0.6 µm`, uniform fingers → `HVNESD.2` OK; Option-A pads don't even instantiate it). | **DONE (proof below)** |
| **B3-5** | `PP-03` Option-A up-diodes on `pad_wirepad` (USB) & `pad_txpad` (WIRE_TX) | **ANALYSIS + PROPOSED FIX (no ESD changes made):** Compares on-chip `rftx_band.py`-style local `ESD_RAIL` removal of `DVDD` up-diodes vs test-board powered-off isolation / OVP switches (COB-frozen compliant). **Recommends test-board OVP/isolation switches (Option 1)** for both pads because `pad_wirepad` CDM 2 A has only 0.34 V oxide margin (local clamp breaks CDM) and `pad_txpad` local `ESD_RAIL` adds `+0.35–0.45 pF/leg` into 3.24 Gb/s return loss & requires a new bigFET clamp. | **DONE (analysis & recommendation below)** |

---

## 2. Item B3-4 Proof: Clamp `nfet_06v0` `L = 0.7 µm` Is NOT a Violation

- **GF180 DRM §14.4.3 (`drm_14_4_3.html`, "Design Guidelines for 5V/6V HV SAB NMOS Device"):** `G_HVNESD.3` (`0.8 µm`, marked *Recommended*) applies to silicide-blocked (`SAB`, `HVNESD.7`) snapback ESD NMOS with `DCGS = 1–4 µm` drain ballast (`HVNESD.8`) and `LVS_Source` (`HVNESD.11`).
- **GF180 KLayout `esd.rb:101–105` (`ESD.pl`):**
  ```ruby
  esdpl_l1 = poly2_drawn.overlapping(dualgate).interacting(esd).edges.and(tgate_edges)
  esdpl_l  = esdpl_l1.width(0.8.um, euclidian)
  ```
  `ESD.pl` checks ONLY 5V/6V NMOS interacting with physical ESD implant `ESD (24/0)`.
- **Our custom rail clamp (`pad_isolated_rail_clamp` in `pad_rftxpad`, `pad_rf_pair`, `pad_single_leg`, `stress_safe_clamp.py`):**
  - Uses standard salicided `nfet_06v0` (`PL.2` minimum `L = 0.6 µm`; drawn at `L = 0.7 µm` = `+0.10 µm` margin, uniform across all 80 fingers → `HVNESD.2` satisfied), with **zero `ESD (24/0)` implant** and **zero `SAB` silicide block**, operating in active channel conduction (RC-triggered bigFET / diode-connected active shunt), not bipolar snapback.
  - Furthermore, the four Option-A pads (`pad_txpad`, `pad_wirepad`, `pad_hspad`, `pad_refpad`) do not instantiate the custom rail clamp at all (they discharge into the provider ring clamp `gf180mcu_fd_io__dvdd`).
- **Conclusion:** Keep `L = 0.7 µm` unchanged.

---

## 3. Item B3-3: `ESD_MK (24/5)`, `Latchup_MK (137/5)`, `esd.rb` & DRM `IO.1–4` Audit

### 3.1 What `pdk_792ef67` KLayout DRC Actually Checks
- **`ESD_MK (24/5)`:** Used ONLY in `geom.rb:98` (offgrid/angle check) and `sab.rb:115,172` (to *waive* `SB.12`/`SB.16` silicide-block spacing on ESD devices). **`esd.rb` does NOT reference `ESD_MK (24/5)`** — it checks only `ESD (24/0)` physical implant, which is absent from both our custom pads AND GF's own `gf180mcu_fd_io__bi_t` / `in_c` cells (`ESD_IMP 24/0 = 0`).
- **`Latchup_MK (137/5)`:** Used ONLY in `geom.rb:87` (offgrid/angle check). **The open-source GF180 KLayout DRC deck has zero coded `IO.1–4` or `LU.1–5` rules.**
- **Reference (`gf180mcu_fd_io.gds`):** GF's `bi_t` and `in_c` draw `ESD_MK (24/5)` (2 shapes, `6,716 µm²`), `Latchup_MK (137/5)` (2 shapes, `3,934 µm²`), and `LVS_IO (119/5)` (1 shape, `9,626 µm²`), while `dvdd` draws none (`0/0/0`).

### 3.2 Independent KLayout DRM `IO.1–4` Audit Across All Custom Pad Families
Because `pdk_792ef67` does not code `IO.1–4`, we traced pad-connected active diffusions (`PAD -> M5..M1 -> Contact -> NDIFF/PDIFF`) in KLayout Python and measured DRM §14.3.2 `IO.1–4` directly against GF's `gf180mcu_fd_io__bi_t` as benchmark:

| Family | Pad `NDIFF` / `PDIFF` (`µm²`) | `IO.1(ptap)` `≤15 µm` | `IO.1(a2)` `ntap ≤15 µm` | `IO.1(b)` `pdiff→ntap ≤2 µm` | `IO.2` `ntap <2 µm` | `IO.3(ntap/a2/b)` | `IO.4` `ptap <2 µm` |
|---|---:|---:|---:|---:|---:|---:|---:|
| *Benchmark: GF `fd_io__bi_t`* | 1449 / 1800 | (interior) | (interior) | **0.0** | **0** | `b=0.0` | 4 |
| `pad_wirepad` | 225 / 360 | **0.0** | 142.0 | **0.0** | 40 | **0.0 / 0.0 / 0.0** | 104 |
| `pad_hspad` | 225 / 225 | **0.0** | 142.0 | **0.0** | 40 | **0.0 / 0.0 / 0.0** | 80 |
| `pad_refpad` | 225 / 360 | **0.0** | 142.0 | **0.0** | 40 | **0.0 / 0.0 / 0.0** | 104 |
| `pad_rf_pair` | 270 / 270 | **0.0** | 229.0 | **0.0** | 48 | **0.0 / 0.0 / 0.0** | 96 |
| `pad_rftxpad` | 450 / 360 | **0.0** | 397.2 | **0.0** | 40 | **0.0 / 0.0 / 0.0** | 104 |
| `pad_single_leg` | 180 / 180 | **0.0** | 144.2 | **0.0** | 32 | **0.0 / 0.0 / 0.0** | 80 |
| `pad_tlp` | 90 / 90 | **0.0** | 90.0 | **0.0** | 0 | **0.0 / 0.0 / 0.0** | 16 |
| `pad_txpad` | 180 / 405 *(diode count)* | **0.0** *(lu.json: 0 @ 15 µm)* | same `nd2ps` PCell | **0.0** | same PCell | **0.0** | same PCell |

**Key findings & recommendation on B3-3:**
1. **Strong pass on `IO.1(ptap)`, `IO.1(b)`, and all of `IO.3(a1/a2/b)` (`0.0 µm²` uncovered everywhere):** Every pad-site `diode_pd2nw_06v0` has both an internal N-well tap and an outer P-sub guard ring (`lu.json` confirms 0.0 µm² uncovered at 15 µm across all custom pads).
2. **Two real structural differences vs foundry `IO.1–4`:**
   - **`IO.1(a2)`:** The stock GF180 Magic `diode_nd2ps_06v0` PCell includes a P-sub tap ring around the N+ cathode, **without** a second outer N-well guard ring tied to `VDD`. Under negative pad undershoot (`< −0.6 V`), minority electrons injected into P-sub rely on spacing to nearby N-wells (~25–30 µm to the `pd2nw` row; > 200 µm to core circuitry).
   - **`IO.2` / `IO.4`:** Stock Magic diode PCell guard rings are `~0.42–0.60 µm` wide rather than the `2.0 µm` I/O ring guideline.
3. **Marker recommendation:** Do **not** blindly stamp `ESD_MK (24/5)` or `Latchup_MK (137/5)` onto custom pads unless wafer.space's foundry signoff deck requires them (open-source KLayout DRC does not check `IO.1–4` on `137/5`, whereas stamping `137/5` could trigger foundry-side `IO.1(a2)`/`IO.2`/`IO.4` errors on the stock Magic diode PCells!). Confirm with wafer.space whether custom I/O pads without `ESD_MK`/`Latchup_MK` pass shuttle DRC (note `gf180mcu_ef_io__bi_t` itself ships with `ESD_MK=0, Latchup_MK=0`!).

---

## 4. Item B3-5: `PP-03` Option-A Up-Diodes on `pad_wirepad` (USB) & `pad_txpad` (WIRE_TX)

*(Analysis + proposed fix only; zero ESD changes made awaiting `coordinator-A` ruling.)*

### 4.1 The Two Failure Mechanisms
1. **`pad_wirepad` (`pt_wired` `USB_DP/DN`, contacts 56/55; risk `PC-31`):**
   - Option A places 8× `diode_pd2nw_06v0` per leg (`5 + 3 left`) directly from `PAD_P/N` to `DVDD`.
   - A USB 2.0 VBUS-to-D+/D− short (`5.25 V`) forward-biases the up-diodes by `~1.95 V` above `3.3 V` (or `5.25 V` when unpowered), driving **`1.0–1.9 A`** through the Al bond wire (100 K fusing/DC limit `0.233–0.34 A`, `package-channel.md:78`) and pulling core `VDD` to **`4.4–4.9 V`** (exceeding `3.63 V` DC & `5.0 V` transient 3.3 V oxide screens).
2. **`pad_txpad` (`pt_wired` `WIRE_TX_P/N`, contacts 52/51; risks `PC-68`, `PC-71`, `B55`):**
   - Option A places 9× `diode_pd2nw_06v0` per leg (`4 + 3 + 2`) directly from `PAD_P/N` to `DVDD_P/N`.
   - Plugging a powered HDMI/TMDS sink (`3.3 V` through `50 Ω` pull-ups on both legs) into an unpowered die drives **`90–115 mA`** total through the up-diodes, lifting floating die `VDD` to **`2.4–3.1 V` in ~0.2 ms** (defeating on-chip POR; only `RESET_N` held low by `B1`/`B49` keeps the chip in reset) and exceeding `pad_txpad` diode finger EM (`1.8×`). In 100BASE-TX (`B39`/`B55`), any centre-tap voltage `> VDD + 0.30 V` also conducts into `DVDD`.

### 4.2 Fix Options Comparison (Respecting Fixed COB Carrier Ruling)

| Option | Target | How it works | Silicon / COB change | Performance / ESD impact | Feasibility & Verdict |
|---|---|---|---|---|---|
| **Option 1 (RECOMMENDED): Test-board powered-off isolation & USB OVP switch** | Both `pad_wirepad` (contacts 56/55) & `pad_txpad` (contacts 52/51) | **USB (`pad_wirepad`):** Place a USB 2.0 HS VBUS-short-protected OVP/isolation switch (e.g., TI `TPD3S714` / `TS3USB221` + `OVP` or `FSUSB42` + current-limited OVP, `C_on ≤ 1.5 pF`, `R_on ≤ 4 Ω`, auto-disconnect `< 10 µs` on `V > 3.6 V`, Hi-Z when die VDD = 0 V) on the test board between the USB connector and COB contacts 56/55 (fits inside USB `10 pF` budget: die `≤ 5 pF` + TVS `0.5 pF` + switch `1.5 pF` = `7.0 pF ≤ 10 pF`). **WIRE_TX (`pad_txpad`):** For TMDS carriers, place a powered-off-isolated HDMI/TMDS switch or level-shifting buffer (e.g., `PI3HDMI412` / `TMDS141`, Hi-Z when die VDD = 0 V) on contacts 52/51, and sequence the 100BASE-TX TX CT supply (`B39`/`B55`) strictly after die PG. | **ZERO silicon, ZERO COB carrier, ZERO connector pin changes** | Zero pad C increase on die; preserves qualified `pad_wirepad` b7 (HBM 2 kV / CDM 2 A) and `pad_txpad` a16 (HBM 1 kV / 3.24 Gb/s eye) | **STRONGLY RECOMMENDED** for both pads — closes `PC-31` and TMDS back-feed cleanly on the test board. |
| **Option 2: On-chip local `ESD_RAIL` + bigFET clamp (`rftx_band.py` pattern, remove `DVDD` up-diodes)** | `pad_txpad` only (cannot work on `pad_wirepad`!) | Replace `PAD -> DVDD` up-diodes with `PAD -> local ESD_RAIL` up-diodes + local bigFET clamp (`pad_isolated_rail_clamp`), exactly like `pad_rftxpad t8` (`PC-81b`). | Major `pad_txpad` redesign (`+~280 × 120 µm` clamp area, new `tx_pad_layout.py`, full re-qual) | **On `pad_wirepad`: FAILS** — `pad_wirepad` CDM 2 A is already `7.66 V` vs `8.0 V` (only `0.34 V` margin); adding a local clamp with trigger `> 5.5 V` (to survive 5.25 V VBUS) pushes CDM well past `8.0 V` oxide breakdown. **On `pad_txpad`: risky** — adds `+0.35–0.45 pF/leg` (like `rftxpad t8` `+0.40 pF`), degrading 2.5–3.24 Gb/s return loss & eye, plus high tapeout schedule risk. | **REJECTED for `pad_wirepad`; NOT recommended for `pad_txpad`** unless a board-free TMDS-hot-plug silicon requirement overrides schedule & 3.24 Gb/s RL. |
| **Option 3: Stacked 2-diode string `PAD -> DVDD`** | `pad_txpad` (100BASE-TX CT margin) | Two series `diode_pd2nw_06v0` raise DC turn-on from `VDD + 0.5 V` to `VDD + 1.1 V`. | Moderate `pad_txpad` redesign | Still back-feeds unpowered die (`3.3 V − 1.2 V = 2.1 V`, still defeats POR!) AND adds `+0.8–1.2 V` ESD clamp drop (breaks HBM/CDM voltage margin). | **REJECTED** (does not solve unpowered back-feed and hurts ESD). |

**Accepted action on `PP-03` (`coordinator-A 2026-11-29T09:50Z`):** Keep Option-A ESD structures intact on both `pad_wirepad` and `pad_txpad`; test-board USB OVP switch (`PC-31`, `B46`) and TMDS powered-off isolation switch (`B9`, `B53`) committed to `spec/board-requirements.md` (`ac4c3fa2`).
