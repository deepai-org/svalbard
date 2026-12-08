# MOD-05 SHA-Matched Block Evidence Audit — `pt_rf` (`v5rel-rf`)

- **Date:** 2026-12-08
- **Scope:** All **31** remaining `v5rel-rf` shortlist blocks after Coordinator-A's `97a81d33` (`verification/mod05/wired/` cleared the shared wired/pad/island_support/timing blocks, provider IO cells, and `selected_host_output`).
- **Result:** **31 / 31 PASS, 0 `DEAD/FAIL` blocks.** Combined with `verification/mod05/wired/`, `evidence_audit.py /home/ubuntu/svalbard-v5b-rfrel/scratch/integration/v5rel-rf` reaches **`shortlist (0)`**.
- **Tools (all containers run `--cpus 1 --memory 4g`, `OMP_NUM_THREADS=1`, pinned analog image `sha256:bd7a702b...`):**
  - DRC: KLayout 0.30.9 `gf180mcu.drc` deep (`main = all,-antenna,-density,-cup` + `antenna`), variant D.
  - Read-back LVS: Magic 8.3.678 `gds read -> extract all -> ext2spice lvs` + Netgen 1.5.323 (`gf180mcuD_setup.tcl`), plus KLayout 0.30.9 `gf180mcu.lvs` on `atb_pad` (`05d3b266`).
  - Functional sim: ngspice-46 (KLU / sparse) directly on fresh Magic C-extracted netlists (`*.rb.ext.spice`) read back from the exact shipped GDS bytes, or SHA-matched v4/v5 R+C qualification reports.

## Key Audit Findings & Cross-Checks

1. **Zero `DEAD/FAIL` blocks across all 31 `rf`-only blocks (and all 15 cross-checked shared timing/RF blocks).** Every INT-37 `diode_lvpwell_fix.py` block passed fresh KLayout `main+antenna` DRC (`0/0`), fresh Magic read-back LVS (exact device & net counts, `0` property errors, zero well-bridging shorts), and extracted ngspice functional checks.
2. **`atb_pad` (`05d3b266`, shipped on `v5rel-rf` only):** Explicitly verified with KLayout DRC (`main=0, ant=0`), **both** Magic/Netgen read-back LVS (`31/31` devices, `18/18` nets, unique match) **and** KLayout GF180 flat read-back LVS (`Congratulations! Netlists match.`), plus extracted ngspice (`SEL=0 -> 15.7 nV`, `SEL=1 -> 1.1995 V` tracking `PAD=1.200 V`). Confirms zero cell-internal LVPWELL shorts.
3. **Non-blocking hygiene finding — `analog/rf_tx/rfdriver.spice` reference drift:** `HEAD`'s `analog/rf_tx/rfdriver.spice` carries 32 extra unpublished cascode fingers (`197` vs `165` `nfet_06v0`) left over from study commit `06df4e7e` (`RFT-07 study (not published)`). Shipped `rfdriver.gds` (`dbdd4205`) is the published `i13` cell (`a3865677`) and matches `a3865677:.../rfdriver.spice` (+ 9 antenna diodes) **123/123 devices, 69/69 nets, 0 property errors**, and passes both standalone ngspice (`58.12 mA, +22.0 dB` at 2.4 GHz) and full TX R+C HE20 OFDM (`he20_report.json`).
4. **Shared blocks independently cross-checked before `97a81d33`:** `pt_aosc` (DRC 0/0, LVS 34/34, 48.5 MHz), `pt_bb_tap` (DRC 0/0, LVS 41/41, -1.38 dB), `pt_clk_obs16` (DRC 0/0, LVS 494/494, 100 MHz), `pt_clockmux` (DRC 0/0, LVS 161/161, 5/5 rail-to-rail), `pt_obs_pre4` (DRC 0/0, LVS 40/40, 250 MHz div-4), `pt_pll_ring` (DRC 0/0, LVS 354/354 & 729/729 incl. 20 antenna diodes), `pt_prescale` (DRC 0/0, LVS 98/98, 150 MHz div-16), `pt_refvcm` (DRC 0/0, LVS 6/6), `pt_ring_osc` (DRC 0/0, LVS 55/55, 206.9 MHz), `pt_vco_replica` (DRC 0/0) — all PASS, consistent with `verification/mod05/wired/`.

## Summary Table (31 `rf` MOD-05 Records)

| Block | Shipped SHA | Verdict | DRC | LVS | Sim / Functional |
|---|---|---|---|---|---|
| `atb_pad` | `05d3b266` | `STALE->RERUN` | 0/0 CLEAN | Magic 31/31 + KLayout match | SEL=0 -> BUS=15.7 nV (off); SEL=1 -> BUS=1.1995 V tracking PAD=1.200 V ( |
| `pad_rftxpad` | `12e14aaf` | `COVERED` | 0/0 CLEAN | Unique match | projects/programmable_transceiver_platform/analog/pads/generated/stress- |
| `pt_adc_i` | `7805498b` | `STALE->RERUN` | 0/0 CLEAN | Unique match | DONE_A=3.65 V, DONE_B=3.41 V, I_DD=5.27 mA; +0.6 V -> CODE[9:8]=01, -0.6 |
| `pt_adc_q` | `ea7e823b` | `STALE->RERUN` | 0/0 CLEAN | Unique match | DONE_A=3.65 V, DONE_B=3.41 V, I_DD=5.27 mA; +0.6 V -> CODE[9:8]=01, -0.6 |
| `pt_bbfilter_i` | `d1155d67` | `COVERED` | 0/0 CLEAN | Unique match | RX 0 dB gain=-0.271 dB, peaking=0.898 dB, f3dB=14.05 MHz, I_DD=4.70 mA,  |
| `pt_bbfilter_q` | `a0b9f9c9` | `STALE->RERUN` | 0/0 CLEAN | Unique match | dc_gain=-0.236 dB, out_cm=1.649 V, I_DD=5.233 mA, 50 MHz rejection=-15.4 |
| `pt_char_rffet` | `21c7f9e1` | `STALE->RERUN` | 0/0 CLEAN | Unique match | Id(1.0 V)=0.333 mA, Id(1.8 V)=1.737 mA, gm_max=1.934 mS, Vth=0.794 V |
| `pt_core_bias_rf` | `98a7adf6` | `COVERED` | 0/0 CLEAN | Device LVS 1528/1528 + 3 neg | Vbg=1.207..1.219 V, I_out=7.66..11.99 uA, I_VDD=0.097..0.201 mA) |
| `pt_dac_i` | `0253061b` | `STALE->RERUN` | 0/0 CLEAN | Unique match | Vdiff(-512)=-1.009 V, Vdiff(+511)=+0.9985 V, full-scale swing=2.007 Vpp_ |
| `pt_dac_q` | `dc84eebf` | `STALE->RERUN` | 0/0 CLEAN | Unique match | Vdiff(-512)=-1.009 V, Vdiff(+511)=+0.9985 V, full-scale swing=2.007 Vpp_ |
| `pt_digital_macro` | `7a6ff91a` | `COVERED` | 0/0 (metrics.json) | LVS=0 (metrics.json) | projects/programmable_transceiver_platform/integration/macro/rf/gls-repo |
| `pt_lc_qvco5` | `68b92149` | `COVERED` | 0/0 CLEAN | Unique match | Q=3.5 margin 3.09x TT / 2.54x SS 3.50 V, 2.40-2.50 GHz across +/-15% L,  |
| `pt_lna` | `53ad8b9a` | `STALE->RERUN` | 0/0 CLEAN | Unique match | I_DD=18.23 mA, V_dcm=3.053 V, S21_peak=+1.80 dB at 2.44 GHz (S21_2g44=+1 |
| `pt_lna_deg` | `63277164` | `DERIVED-OK` | 0/0 CLEAN | Full-stack M1..M5 A<->B continuous | 100 um outer, 2 turns, 15 um width, 12 um underpass, M5 area=9162 um2 -> |
| `pt_lna_ind` | `283e916e` | `DERIVED-OK` | 0/0 CLEAN | Full-stack M1..M5 A<->B continuous | 220 um outer, 4 turns, 20 um width, 12 um underpass, M5 area=43742 um2 - |
| `pt_lo_ext` | `87bf2a1b` | `STALE->RERUN` | 0/0 CLEAN | Unique match | f_out=2.400 GHz, V_LOI_diff=2.153 Vpp, V_LOQ_diff=2.064 Vpp |
| `pt_lo_lf` | `28b4b386` | `STALE->RERUN` | 0/0 CLEAN | Unique match | Z_CP(10 kHz)=53.48 kOhm -> C_total=297.6 pF, Z_CP(1 MHz)=7.10 kOhm, Z_CP |
| `pt_lo_mmd` | `3436200d` | `COVERED` | 0/0 CLEAN | Unique match | scratch/v5/lo17/lo17_summary.json (ngspice 49/49 extracted R+C cases PAS |
| `pt_lo_mmd_qdum` | `bf1b484c` | `STALE->RERUN` | 0/0 CLEAN | Unique match | I_DD=7.74 mA, C_in(LP, 2.4 GHz)=151.7 fF |
| `pt_lo_obs` | `98625d6c` | `STALE->RERUN` | 0/0 CLEAN | Unique match | OBS toggles rail-to-rail (-0.03..3.36 V) at f_out=299.9 MHz (exact divid |
| `pt_lo_pfdcp` | `bf80a5b7` | `STALE->RERUN` | 0/0 CLEAN | Unique match | I_CP(UP)=+98.35 uA, I_CP(DN)=-97.83 uA (0.53% UP/DN match) |
| `pt_lo_txbuf` | `35572e00` | `COVERED` | 0/0 CLEAN | Unique match | typical 36.79 mA, 90.22 deg IQ, 50.0% duty; ss 3.15 V chip-strap PASS) + |
| `pt_lo_vreg` | `51598c97` | `STALE->RERUN` | 0/0 CLEAN | Unique match | VOUT=2.697 V, I_Q=20.52 uA (exact match to scratch/reviews/rc_audit/resu |
| `pt_lo_vtdet` | `27a57199` | `STALE->RERUN` | 0/0 CLEAN | Unique match | DET(2.5 V)=5.4 nV, DET(3.25 V)=3.30 V, V_trip=3.025 V (=0.917*VDD, match |
| `pt_pll_vreg2` | `b2af4c26` | `STALE->RERUN` | 0/0 CLEAN | Unique match | VOUT_TX=2.948 V, VOUT_CDR=2.948 V, I_VIN=14.02 mA (r1 TIM-38 BYP fallbac |
| `pt_rfdriver` | `dbdd4205` | `STALE->RERUN` | 0/0 CLEAN | Unique match | I_DD=58.12 mA, 2.4 GHz AC gain=+22.0 dB; plus scratch/v5/he20/he20_repor |
| `pt_rxmix_i` | `98476703` | `COVERED` | 0/0 CLEAN | Unique match | nom 24.22 dB / 4.60 mA, real_tt 21.40 dB, real_ss 19.49 dB) + scratch/v5 |
| `pt_rxmix_q` | `ef37c5d4` | `STALE->RERUN` | 0/0 CLEAN | Unique match | I_DD=3.06 mA (hib=0), V_BB_pp=51.0 mVpp downconversion confirmed |
| `pt_txmix_i` | `5c0d4c97` | `STALE->RERUN` | 0/0 CLEAN | Unique match | I_DD=1.014 mA, V_RF_diff=135.8 mVpp; plus scratch/v5/he20/he20_report.js |
| `pt_txmix_q` | `24319dad` | `STALE->RERUN` | 0/0 CLEAN | Unique match | I_DD=1.014 mA, V_RF_diff=135.8 mVpp (exact symmetry with pt_txmix_i) |
| `pt_txsum` | `ecb01298` | `STALE->RERUN` | 0/0 CLEAN | Unique match | gain_2g4=-0.185 dB; plus scratch/v5/he20/he20_report.json full TX R+C HE |
