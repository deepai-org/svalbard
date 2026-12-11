## Summary for bring-up (`pt_wired` v9)

**Mandatory bring-up and board rules** (`spec/bring-up.md`, `spec/board-requirements.md`, `tools/bringup/sequence.py`):
- **Wait `≥ 50 ms` after VDD reaches 90 % before SPI access** (`BRD-03` closed: extracted v3 POR releases at `35.11–46.19 ms`). **Boot over SPI first; keep `host_word_clk ≤ 110 MHz` until the die is trimmed** (`DIG-08/09`, `BRD-03`). With the v2 digital macro (`c94567fc`), the boot path (POR, SPI, reset, register file) closes at untrimmed `ss / 3.15 V`.
- **PLL regulator bring-up (`TIM-40`, closed in v6).** The wired r3 regulator has independent TX and CDR feedback loops. With `BYP_TX=1, BYP_CDR=0`, the extracted v6 CDR rail dropped about 23 mV. The previous 1.33–1.49 V collapse and mandatory bypass ordering applied to r1/r2. The earlier startup sequence remains available as a precaution in `spec/bring-up.md`.
- **Slow dies run at the `3.50 V` supply trim and are capped at `2.4 Gb/s` line rate** (`60 MHz` quarter-rate word clock, `debug.host_link.rate = div2`; `DIG-09`, `WRX-20` slow-die cap verified `0/112` errors on `pt_ctle` r6 R+C; `WRX-02` closed at `2.40 Gb/s` down to `40 mVppd`; `PDN-19` Option a bounded: `spec/test-board-models.md` §4 proves worst LDO high `3.563 V ≤ 3.63 V`, leaving `67 mV` margin for on-die peak overshoot). Do not arm `pt_monitor` on `aosc` before setting the `3.50 V` trim on a slow die.
- **`ATB0`/`ATB1` debug path note (v3 Track 5 `atb_pad`, `ESD-08` CLOSED on both chips):** `pt_wired` v3 (`v3rel-wired-s5e`) adds a `175 Ω` `ppolyf_u` series ESD resistor (`XRESD`) + 6 V CDM clamp + 6 V OVP/pass-gate devices inside `atb_pad` (`ESD-08` closed in silicon). Use high-impedance DMM/scope probes (`≥ 1 MΩ`) when measuring `ATB0`/`ATB1` voltages (series resistance `~175 Ω` + pass-gate Ron).
- **Use the separate, keyed `pt_wired` test board (`BP-5a`).** Never cross-mate a `pt_wired` COB carrier onto a `pt_rf` test board (extra `VDD` contacts `27, 47, 50` and `VSS` contacts `12, 13, 15, 17, 26, 57`).
- **Fit the test-board USB 2.0 HS OVP/isolation switch (`B46`) and TMDS powered-off isolation switch (`B9`)** (`PP-03`, `B53`). Keep `B9` open whenever the `wired` island is off to avoid TMDS partner back-feed into `pt_detect` (`WRX-25`, `B53` note 6). Enforce `B52` supply slew `≤ 0.3 V/µs` (no hot-plug).

**v9 changes (`v9-wired-pll`, filled GDS `9b6b8906`, precheck 1.8.3 / PDK `18519922`: density, zero-area, antenna, magic DRC, KLayout DRC all `0`; chip smoke PASS; full-chip LVS gate 0 findings):**
- **`TIM-13` improved, still an erratum:** shared `pt_pll_ring` with the stage-0 ASYM_RESET clamp removed (`scratch/v9/tim13/REPORT.md`, `ca1670b8`): tt R+C worst phase-spacing error `64.6 → 36.8 ps`, ff `15.1 ps`, ss `91.5 ps` against ±20 ps. The ring restarts after re-enable. The TX trim absorbs the residual.
- **Routing:** this bundle keeps the signed v8 routing (Item 1 wide-TX reroute not yet in it). A coordinator-A ECO reroute of the six SIGW nets was clean but worse than v8 on 5/6 nets and was rejected. Coordinator-B's six-net candidate (`d49c58a4`, 57–73 % lower R, 0 M1) replaces this bundle only if it passes full DRC and the filled 1.8.3 precheck; until then the errata below for `INT-39` / `WTX-08` stand.
- **Precheck version:** releases now run gf180mcu-precheck 1.8.3; signed v8 also passes it (`scratch/v9/precheck/v8-exclusions.json`).

**v8 wired layout: none changed.** v8 ships the v6/v7 filled GDS `b13ff463` unchanged (verified bytes). v8 Item 2 (keep the wide TX nets off Metal1) failed on all three methods, each judged on its final post-antenna DEF: a 4 µm Metal1 NDR width (`68d443b9`: 67–90 µm M1 left on TX_MAIN_P/POST_N/POST_P, 2 shorts); Metal1 obstructions on the SIGW guide channels (`02e0a52f`: only 12 channel boxes outside macros, 360 µm M1 on TX_POST_P, 2 shorts); and a Metal2 floor for global and detailed route (`f1bdf327`: 0 µm M1 on all 15 protected nets, but 49 shorts, HOST_CLK 754→960 Ω, RAIL_wired_tx 183→209 Ω, 8/15 nets worse than v7; independently measured by coordinator-B). Item 4 (INT-39 retry) was therefore not run, and INT-39 stays open. v8 adds register and bring-up evidence only: TIM-13 ring phase spread 62–65 ps (0.15 UI) at tt against ±20 ps (`scratch/v8/tim13/REPORT.md`), PDN-02 boot/droop figures, and a corrected ledger rule (no requirement passes without shipped-geometry evidence).

**v7 changes: none to the layout.** v7 ships the v6 filled GDS `b13ff463` unchanged (verified bytes; v6 sign-off, precheck and K-suite records apply). v7 Item 2 (wider TX routing) did not pass: iteration 3 cut width-aware TX resistance by 238–302 Ω, but the route had 2 DRT shorts (VSS__HK342) and 9/15 protected nets over limits vs 6 on v6 (detailed route put up to 386 µm of the wide TX nets on Metal1); Item 3 (WTX-08) was skipped under the tt-only ruling. This ERRATA.md also lists open register rows the v6 generator dropped (`VER-KL1`).

**v6 changes (`v6rel-wired` at `1201182d`, filled GDS `b13ff463`, GDS shas in `source.txt`; plan and outcome in `spec/v6-plan.md`):**
- **`WTX-12` closed:** `term_buffer` ECO2 (`6d3ab515`) + `pt_txpad_bias` (`8d48d947`): ss 3.15 V `48.5 → 4.07 mV`, every corner `≤ 7.13 mV`, MC max `8.4 mV`, PM `≥ 61°`.
- **`WTX-08` improved, still an erratum:** `pt_txpad_bias` raises the TX swing by `+4 %`; the swing stays below the PCIe level.
- **`TIM-40` closed:** `pt_pll_vreg2 r3` (`a1d79370`) splits `VG` into two OTA loops (91/91 R+C decks). The earlier startup sequence is optional on r3. `TIM-38` (DJ `7.88 / 10.48 ps`) stays risk-accepted.
- **`INT-37` closed:** generator-fixed `atb_pad` (`7343c60f`, v4 origin, LVPWELL on every n+ diode; chip check 58 GDS, 0 FAIL).
- **`WRX-01` narrowed (bring-up rule, v6 `scratch/v6/wrx01/REPORT.md`):** at ss 3.50 V, 2.4 Gb/s the extracted CDR loop locks and tracks `+300 ppm` from a settled ring residual of about `−5000..+3000 ppm` and diverges fast beyond `+3000 ppm`; ss 3.15 V, ff and tt 3.24 Gb/s lock near zero residual. **Aim the FLL hand-over slow** (the v4/v5 'aim fast' rule was based on mislabelled residuals) and set `cfg_fll_loss != 0`; slow dies run at the `3.50 V` trim with the `2.4 Gb/s` cap.
- **Wired first light (v6 Item 1-W, `scratch/v6/firstlight-wired/REPORT.md`):** extracted TX → channel → RX + CDR chain at tt `0/2092` errors (also with the R+C `pt_slicer` bank, `0.32 UI` phase pk-pk) and ss 3.50 V RX + CDR `0/2092`; negative controls fail. No dead path found. Not covered: a transistor-level TX at ss 3.50 V.
- **`MOD-05` mitigated:** every shipped block GDS has a sha-matched DRC/LVS/sim record (`verification/mod05/wired/`), 0 dead blocks.
- **`INT-39` not changed on `pt_wired`:** widening the HS/clock nets (`6b87d1c9`) made the route gate fail (DRT short `TXPH[3]` into `wiredtx`, HSRX_P spacing), so it was dropped (`1201182d`); wired v6 ships the first-light-verified routing.
- **Still errata in v6 (see `ERRATA.md`):** `HL-06` host-link timing (v4 `pt_core` / digital macro `77f10d5f` ship), `WTX-08` swing, `WRX-01` (narrowed), `TIM-38` (risk-accepted), `INT-39` (default-width HS routing), ATB codes 10/25.
- **Sign-off:** `signoff.sh` 16/16 PASS, precheck 1.8.2 `0` in every check, K1–K11 PASS (K2IR `0/482`), `verify_release` vs v5: 0 fails, 0 regressions.

**v5 changes (`v5rel-wired`, GDS shas in `source.txt`):**
- **`PDN-13` closed on `pt_wired`:** `detect.VSS` gets a narrow multi-cut hook (`HOOKMC_N`, `6153da34`): 1 cut / 10.8 mV → 4 cuts / 2.7 mV, K2IR `0/482`.
- **`INT-37` `atb_pad` (erratum on `pt_wired`, as in v4):** 1 n+ diode in `atb_pad` has no LVPWELL. The LVPWELL fix (`e0669d9b`) moves the cell's bbox and LEF pins by `0.86 µm`, so it needs a fresh route; `pt_wired` v5 was routed before it and ships the v4 cell (`2e3e49a9`). `pt_rf` v5 ships the fixed cell.
- **`WRX-01` (bench, sim only, `850c9d63`):** the v4 closed-loop failures came from the bench phase-detector stand-in (dn1/dn3 legs paired wrongly), not from the RTL or silicon; with the stand-in fixed the tt closed loop runs `0/804` errors. ss 3.15 V lock is still unproven (erratum). The v4 FLL hand-over rule stays as a precaution.
- **USB 2.0 HS turnaround (`DIG-03`, bench, sim only, `58d9d973`):** HS turnaround meets `327.4 ns` worst case only with quarter-rate capture (`wire_rx_clk 48 MHz`), the detector clock from the board `AUX` `312.5 MHz`, `debounce_diff = 2`, `ta_delay = 0`, and **pre-staged responses** (D2H + H2D ≥ 549 ns). With the reset values it takes `710 ns` and fails. Do not derive the detector clock from the ring (false mid-packet EOPs).
- **Not fixed in v5 (v4 hardware shipped):** `HL-06` host-link timing (`pt_core` re-harden failed the gate, `scratch/v5/hl06/REPORT.md`; digital macro is still v4 `77f10d5f`); `WTX-08` swing (pad output-stack headroom, needs a pad redesign; `scratch/v5/wtx08/REPORT.md`); `WTX-12` fails at ss 3.15 V (`48.5 mV` vs `16.5 mV`); ATB codes 10/25 (need RTL).

**v4 changes (`v4a3-wired`, unfilled GDS `b09143bf`, filled `58c22ad9`):**
- **`PDN-18` straps:** strapped rails `−94` to `−98 %` R vs v3, protected nets within `+20 %`; `PDN-13` hooks added.
- **`WTX-08`:** wired TX passes tt/ss/ff at the matched rate; output swing stays below the PCIe level (erratum).
- **Remaining errata (v4):** K2IR `1/482` (`detect.VSS`, single cut; closed in v5).

**v3 changes, chip-killer audits, assembly/power-grid state, and silicon errata:**
1. **v3 Track 5 native silicon fixes (`f89812cc`, `v3rel-wired-s5e`, unfilled GDS `52951433`, per-cell XOR `0/0/0` vs Track 5 masters, Rule-3 ACKed):**
   - **`atb_pad` (`ESD-08` CLOSED on `pt_wired` AND `pt_rf`, GDS `2e3e49a9`):** replaces v2's bare `pfet_03v3` gate on `ATB0`/`ATB1` with a `175 Ω` `ppolyf_u` series ESD resistor (`XRESD`), 6 V `nfet_06v0` CDM clamp (`MCDM`), and all 6 V thick-oxide pad/OVP/pass-gate devices (ON 5 V clamps `VBUS = 2.05–2.30 V` vs v2 `5.00 V`; Magic/KLayout DRC `0`, LVS `0`, Precheck `0`, K8 `0`; final K3 unfilled + filled PASS with **`0` fails** across all 74 openings and `0` thin-oxide devices on any pad node, `4/4` negs detected).
   - **`iso_clamp` (`0bdd7231`) & `iso_clamp_x4` (`0737c80a`) (`PDN-19` crowbar FIXED in silicon on BOTH chips):** gated-input `NAND2(A, ~ISO)+INV` eliminates `ISO=1` crowbar across `A = 0..3.63 V` from v2 `38.9–87.3 µA` down to `≤ 0.50 nA` (`iso_clamp`) / `≤ 1.12 nA` (`iso_clamp_x4`) even at `ff 85 °C 3.63 V` (`ISO 1→0` glitch `≤ 1.25 mV`, unpowered back-feed `0.0 A`, `0` DRC/LVS/precheck/K8 findings). Only `pt_decap_tile` Rule-4 M1 bus width remains open in `PDN-19`.
2. **v3 PDN K2 P0 hook fixes & sign-off root-cause fixes (`PDN-13`, `c22c8f50`, `2addafda`, `a4ce31b6`, `279e5058`, `2f341218`, `25b828a8`, `8acfcfe3`):**
   - All v2 K2 single-cut via EM P0 hooks (`ctle.VSS` 2.6× via cap, `slicer.VSS`, `pll_tx.VSS`, `pll_cdr.VSS`, `rx_aux_clk.VSS`, `rx_ref_in.VDD`) are fixed on `pt_wired` v3 (`v3rel-wired-s5e`, `52951433`); K2 continuity / shorts / island isolation PASS (`0` findings). Remaining K2IR single-cut errata (`2` of `482` pins, tracked in `PDN-13`): `detect.VSS` (`2.4 mA`), `wordclk_rx.VSS` (`2.4 mA`).
   - **Custom 2×2 via LEF & per-layer antenna fixes:** `HMC_Via{1-4}_2X2` (`279e5058`, `0.06 µm` all-sides enclosure); `ROUTE_BLOCKS_M2` north of `ptrim` `T7` (`2f341218`, cleared `5 × ANT.16_i_ANT.3` on `c_ptrim_t7[2]`); `ROUTE_BLOCKS_M4` on `WRX_EW[17] -> antd_135` stub (`25b828a8`, kept `WRX_EW[17]` on Metal2/Metal3 to its diode, clearing `5 × ANT.16_ii_ANT.4` → `chip_antenna182 = 0` and `DRT = 2`); `data_tree_check.py` (`8acfcfe3`, verified `62/62` masters match `origin/main` by git blob SHA).
3. **v3 Track 1 (Precheck 1.8.2) & K1–K11 chip-killer suite (`0` open P0 findings on `v3rel-wired-s5e` `52951433`):**
   - **Precheck 1.8.2 (`PC_VER=182`, PDK `90e033ba`, `9bc6ca8a`):** official wafer.space Precheck 1.8.2 (`0` density, `0` zero-area, `0` antenna, `0` Magic DRC, `0` KLayout DRC); `KSET=analog` fill keep-outs re-verified (`5727` dummy instances stripped, `0` dummy polygons in `53` protected boxes, `INT-40` closed).
   - **K1 full-chip connectivity (`VER-KL2` & `INT-41` MITIGATED, `k1-wired-v3.json`):** PASS — `295/295` instances bound (`60` provider pads, `409/409` macro `c_*`, `35/35` `s_*`, `ref_matches_run_ref_spice=true`, `0` non-bond single-pin nets, `0` P0, `4` documented `PAD-15`/`PAD-19` errata; 3/3 negative controls caught).
   - **K4 bootpath / POR / SPI / `INT-34` / `PWR-13` (`k4-v3.json`) & `TIM-40` (`tim40-v2.json`):** PASS `39/39` on final `(rf s8, wired s5e)` pair (`36/36` pos + `3/3` neg, `all_hashes_match=true`; `spi_e2e` `1011` rail-to-rail across `ff/tt/ss`; 64/64 `TIM-40` ngspice sweeps characterized).
   - **K2 / K3 / K5 / K6 / K8 / K9 / K10 / K11:** K2 continuity/shorts/islands PASS (`0` rail shorts, `usb_gndsw.VSS` 55-cut plate `0.0 mV`, break/short/onecut negs caught); K3 unfilled+filled PASS **`0` fails** (`ESD-08` closed, `pad_wirepad` `PAD-18` verified, `4/4` negs caught); K5 floating-gate PASS (`atb_pad` `37` MOS / `iso_clamp` `8` MOS / `iso_clamp_x4` `10` MOS all `0` float); K6 unfilled/filled GDS & cross-chip guard PASS; K8 well/bulk/latch-up PASS (`42` SPICE / `20,977` MOS, `3,976` NWELL, `3` DNWELL, `715` LVPWELL, `0` wellmerge, `0` P0); K9 structural polarity/switch/ATB/reset PASS (`chip_smoke_reset_ok=true`, `0` P0); K10 PASS (`1,420,168` dummies, `0` drawn touches, `0` pad-opening dummies, `0/53` keep-out boxes, negs caught); K11 PASS.
4. **v3 Track 4 hygiene (`3ff4a2da`, `f1ff1c98`, `f0509a46`):** `INT-41` mitigated (explicit validated `risk_ids` on all `194` rows of `spec/performance-requirements.json`, domain-prefix/`MOD-00` fallback removed from `verify_release.py`, 15/15 selftest PASS); 10 K7 ghost errata closed (`INT-32/33/34/36/37/38`, `PDN-12`, `INT-13`, `PAD-16`, `WRX-24`); `PAD-19` (`pad_tlp` `TLP_TEST` intentional isolated `VDD`/`VSS` float) set to `risk-accepted`; `TIM-40` safe sequence landed; `PDN-19` Option a bounded.
5. **Digital macro (`c94567fc`, `V2R4`, GDS `77f10d5f`, carried unchanged from v2):** exact v1/v0 pin & outline parity (`1676.000 × 1592.960 µm`), DRC/LVS/XOR/antenna `0`, `clamp_check` `58/58`, GLS PASS (`3808/3808`), 12-corner + full OCV + `ff_n40C_3v60` STA PASS (`0` internal r2r hold violations across fast/typ/trim corners; non-blocking untrimmed `ss32 3.15 V` `wstb -> wrx` note `DIG-01`; `fc2` ring counter valid up to `~212 MHz`, `DIG-10`). Retains all safety interlocks (`PP-02/04/05/07/08/10a`, `refvcm` always-on, `INT-04`, `wired_on_ext`) and v2 silicon fixes (`USB-04`, `DIG-11`, `BRD-03`, `CDC-03`, `DIG-13`, `DBG-04` RTL).
6. **Wired blocks, pads, and decap (carried cleanly from v1/v2):** `pad_wirepad` 6 V pull-ups (`PAD-18` closed, `897e2920`, 5 V hot-plug `0.446 nA`; `R_tot = 1669 / 1952 Ω`); `WRX-02` closed (`0/104` down to `40 mVppd` on extracted `pll_ring -> ptrim -> slicer`); `WTX-13` mitigated (`wtx8_casbias` LVS PASS, `ss / 3.50 V` `4.518–4.562 V < 4.60 V`); `WRX-20` CTLE r6 (`4.67 dB` G3 relaxation, `2.4 Gb/s` slow-die cap); `WRX-24` closed (`TERM_VCM` drawn strap `0.138 Ω`); `WTX-12` TX term buffer; `pt_pll_vreg2` r2 (`TIM-38` `7.96 ps`); `82` `pt_decap_tile` cells (`2745.4 pF`, `0` unhooked); `PDN-15`/`WTX-08` serializer DJ; `WRX-25` TMDS back-feed (`B9`); `TIM-39` ring-PLL spur (`45.4 / 83.7 ps`).
7. **Dead-chip rule 1, boot path (`v3rel-wired-s5e`, unfilled GDS `52951433`, macro `c94567fc` GDS `77f10d5f`):**
   - *Chip level, routed layout (functional):* `chip_smoke` layout mode PASS (`145` control ports, `409` control bits, `400` host-link samples `0` mismatches, `0` faults; 3-cut layout negative control caught).
   - *Analog boot path (OpenRCX on `v3rel-wired-s5e` `routed.def` + `hookmc_vias.lef` `6ee09b13` + POR PEX, ngspice `ss 3.15 V / tt 3.30 V / ff 3.45 V` untrimmed):* POR at macro pin releases cleanly once at **`35.11 / 41.17 / 46.19 ms`** (`ff / tt / ss`); `RESET_N` follows board (`0.000 V` low, `VDD` high); floating `POR_BYPASS` stays `0.0000 V`.
   - *Quiet & all-aggressor SPI:* quiet `spi_tt`/`spi_ss` PASS (`32/32` SCLK, `2/2` CS_N, `9/9` MOSI, `16/16` MISO; quiet `spi_ff` default-trap aborted at `2503.28 ns` and was verified cleanly to `4000.0 ns` / `23,004` rows with `.options method=gear cshunt=1e-14 reltol=1e-3`: `32/32/32` SCLK `[-0.002, 3.454] V`, `2/2/2` CS_N `[-0.301, 3.455] V`, `9/9/9` MOSI `[-0.220, 3.661] V`, `16` MISO driver edges). All 3 all-aggressor SPI corners clear `≥ 0.3 V` monotonic `VDD/2` margin by `~3×` with `0` lost/extra edges and `0` reset glitches:
     - `spi_ff_aggr` (`3.45 V`): `cs_n` `[-0.683, 4.149] V`, monotonic `2/2`, **`1.022 / 1.037 V`** margin to `VDD/2`; `sclk` (`32/32`) & `mosi` (`9/9`) within rails.
     - `spi_tt_aggr` (`3.30 V`): `cs_n` `[-0.767, 4.019] V`, monotonic `2/2`, **`0.928 / 0.937 V`** margin to `VDD/2`; `sclk` (`32/32`) & `mosi` (`9/9`) within rails.
     - `spi_ss_aggr` (`3.15 V`): `cs_n` `[-0.749, 3.844] V`, monotonic `2/2`, **`0.877 / 0.884 V`** margin to `VDD/2`; `sclk` (`32/32`) & `mosi` (`9/9`) within rails.
     - Note: `-0.767 V` peak undershoot on `spi_cs_n` is an unclamped-diode upper bound (`bootpath/gen.py` omits `pt_antdiode`) on a 5 V-rated thick-oxide receiver (`gf180mcu_fd_sc_mcu7t5v0__buf_2`, abs max `6.0 V`).
   - *Timing-annotated (SDF) GLS:* Icarus `-gspecify` leaves `dffrnq_1` at X (as v1/v2); timing rests on 12-corner + full OCV post-route STA and function on GLS + layout `chip_smoke`.
8. **Top-level routing (`PDN-18`, `INT-39`) and full v2 → v3 route table:**
   - **Track 3 NO-GO (widening deferred to v4):** `route_rc_ratchet_v3.txt` (`wired s5e`) is committed alongside unchanged `route_rc_ratchet_v2.txt`. **`DRT = 2`** (3× cleaner than `s5d`'s `6`; matches `rf s8`'s `2`). **`pt_wired` `s5e` passes `15/15` protected nets finite and inside the agreed v2→v3 band** (`R ≤ +17.9 %` vs BOTH `v2-wired-b1` build and `route_rc_ratchet_v2.txt`, `0` `R=inf`, all `RAIL_*/VREG_*` 1-cut vias well below `+50 %`), with reductions on `TX_MAIN_N` `-15.5 %`, `TX_POST_P` `-13.8 %`, `TX_POST_N` `-13.7 %` vs build / `-71.1 %` vs ratchet, `VREG_CDR` `-10.2 %`, `RAIL_wired_cap` `-6.7 %`, `RAIL_debug` `-3.0 %`, `HOST_CLK` `-2.4 %`.
   - **Other open analog items:** `WRX-01` (CDR closed loop unproven on extracted `pt_cdr` r13; FPGA oversampling & `AUX_CLK` fallbacks), `TIM-40`, `WRX-26` (`pt_ctle` r6 `DNWELL` shuttle confirmation), `DBG-04` (analog unbuffered leaves on `atb_ctle_pbias` & `CDR_VCTRL`), `PDN-19` (`pt_decap_tile` Rule-4 M1 width only; `iso_clamp`/`iso_clamp_x4` crowbar fixed in silicon).

#### `pt_wired` v2 → v3 protected-net route comparison (`v2-wired-b1` → `v3rel-wired-s5e` `52951433`)

| net | R v2 build → v3 (Ω) | ΔR vs v2 build | ΔR vs v2 ratchet limit | Metal1 µm | 1-cut vias | band (vs v2 ratchet / build) |
|---|---|---|---|---|---|---|
| `HOST_CLK` | 725.7 → 708.0 | -2.4 % | -2.4 % (725.75) | 3.4 → 0 | 19 → 13 | in band |
| `HSRX_N` | 295.4 → 295.4 | -0.0 % | -37.0 % (468.5) | 0 → 0 | 5 → 5 | in band |
| `HSRX_P` | 439.9 → 437.3 | -0.6 % | -0.6 % (439.92) | 0 → 0 | 7 → 7 | in band |
| `RAIL_debug` | 711.8 → 690.6 | -3.0 % | -3.0 % (711.84) | 64.4 → 43.7 | 81 → 84 | in band |
| `RAIL_pll` | 57.8 → 59.2 | +2.4 % | -17.5 % (71.83) | 4.5 → 54.3 | 73 → 78 | in band |
| `RAIL_wired_cap` | 494.8 → 461.4 | -6.7 % | -6.8 % (495.34) | 2.2 → 0 | 53 → 36 | in band |
| `RAIL_wired_rx` | 277.1 → 305.8 | +10.3 % | +6.6 % (286.86) | 334.9 → 144.5 | 62 → 77 | in band |
| `RAIL_wired_tx` | 201.7 → 211.4 | +4.8 % | +4.8 % (201.75) | 47 → 40.3 | 77 → 79 | in band |
| `TX_MAIN_N` | 469.3 → 396.7 | -15.5 % | -17.3 % (479.97) | 5.6 → 0 | 22 → 14 | in band |
| `TX_MAIN_P` | 388.7 → 416.4 | +7.1 % | -16.7 % (499.94) | 0 → 12.9 | 12 → 18 | in band |
| `TX_POST_N` | 485.4 → 419.1 | -13.7 % | -71.1 % (1447.6) | 0 → 13.4 | 20 → 18 | in band |
| `TX_POST_P` | 461.4 → 397.6 | -13.8 % | -13.8 % (461.47) | 2.8 → 0 | 20 → 16 | in band |
| `VREG_CDR` | 266.6 → 239.3 | -10.2 % | -10.2 % (266.61) | 0 → 0 | 17 → 11 | in band |
| `VREG_TX` | 247.9 → 292.4 | +17.9 % | +17.9 % (247.99) | 249.2 → 427.8 | 17 → 15 | in band |
| `WIRE_CK` | 774.9 → 818.5 | +5.6 % | +5.6 % (774.9) | 62.2 → 445.8 | 28 → 26 | in band |

Track 3 trunk straps (v3.1 candidate, not yet released): judged against `route_rc_ratchet_v2.txt` with the agreed band (R ≤ +20 %, 0 opens, rail one-cut vias ≤ +50 %); LVS by name 0 findings, check_conn PASS, chip_antenna 0, route gate 0 pdn shorts, 0 DRT shorts. `route_rc_ratchet_v3_1.txt` records this build. HOST_CLK on pt_rf reads R = inf in route_rc_gate on both v3 and v3.1 (gate artefact; LVS by name connects it).

#### `wired` v3 → v3.1 strapped protected-net route comparison (`v3rel-wired-s5e` `52951433` → `st2-wired-d` `0db11649`)

| net | R v3 → v3.1 (Ω) | ΔR vs v3 | ΔR vs v2 ratchet limit | Metal1 µm | 1-cut vias | band (v2 ratchet) |
|---|---|---|---|---|---|---|
| `HOST_CLK` | 708.0 → 729.8 | +3.1 % | +0.6 % (725.75) | 0 → 58.8 | 13 → 17 | in band |
| `HSRX_N` | 295.4 → 295.4 | +0.0 % | -37.0 % (468.5) | 0 → 0 | 5 → 5 | in band |
| `HSRX_P` | 437.3 → 310.9 | -28.9 % | -29.3 % (439.92) | 0 → 0 | 7 → 7 | in band |
| `RAIL_debug` | 690.6 → 758.1 | +9.8 % | +6.5 % (711.84) | 43.7 → 106.4 | 84 → 89 | in band |
| `RAIL_pll` | 59.2 → 3.3 | -94.4 % | -95.4 % (71.83) | 54.3 → 84.6 | 78 → 69 | in band |
| `RAIL_wired_cap` | 461.4 → 18.5 | -96.0 % | -96.3 % (495.34) | 0 → 0 | 36 → 20 | in band |
| `RAIL_wired_rx` | 305.8 → 267.2 | -12.6 % | -6.9 % (286.86) | 144.5 → 22.4 | 77 → 71 | in band |
| `RAIL_wired_tx` | 211.4 → 187.2 | -11.5 % | -7.2 % (201.75) | 40.3 → 254.2 | 79 → 97 | in band |
| `TX_MAIN_N` | 396.7 → 454.4 | +14.5 % | -5.3 % (479.97) | 0 → 84.6 | 14 → 20 | in band |
| `TX_MAIN_P` | 416.4 → 455.9 | +9.5 % | -8.8 % (499.94) | 12.9 → 342.7 | 18 → 22 | in band |
| `TX_POST_N` | 419.1 → 382.2 | -8.8 % | -73.6 % (1447.6) | 13.4 → 41.4 | 18 → 14 | in band |
| `TX_POST_P` | 397.6 → 425.4 | +7.0 % | -7.8 % (461.47) | 0 → 0 | 16 → 18 | in band |
| `VREG_CDR` | 239.3 → 16.0 | -93.3 % | -94.0 % (266.61) | 0 → 0 | 11 → 0 | in band |
| `VREG_TX` | 292.4 → 256.8 | -12.2 % | +3.6 % (247.99) | 427.8 → 402.1 | 15 → 9 | in band |
| `WIRE_CK` | 818.5 → 832.3 | +1.7 % | +7.4 % (774.9) | 445.8 → 91.3 | 26 → 34 | in band |
