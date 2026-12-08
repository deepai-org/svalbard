# MOD-05 evidence audit, pt_wired (v6 Item 3, A-audit, 2026-12-08)

Run audited: v5rel-wired (`masters.json`), 45 shortlist blocks from `integration/release/evidence_audit.py`.
No block found dead.

Method:
- XOR: `xor.py` (KLayout, flattened top, every layer) of the shipped GDS against the evidenced/pre-INT-37 bytes from git (`xor.txt`).
- Read-back LVS: `scratch/evidence-audit/rb_lvs2.py` (Magic `gds read` of the shipped bytes, netgen and a device census) against the netlist that the function evidence simulated (`lvs/summary.jsonl`, `lvs/<block>/`).
  - `lvs/nodiode/` holds the clockmux/clk_obs16 rerun with antenna diodes stripped from both sides.
- New benches (ngspice, analog image bd7a702b) are in `bench/<block>/`. Each has a negative control.
- Per-block records: `projects/programmable_transceiver_platform/verification/mod05/wired/<block>.json`, with the full shipped sha. They are written by `write_records.py`.

Verdicts:
- DERIVED-OK: the shipped bytes equal the evidenced bytes plus a known transform. The transforms are INT-37 LVPWELL, ASM-10 port antenna diodes (VSS anode) and DCF taps.
- COVERED: a function record exists on the shipped bytes, or on a netlist the shipped GDS LVS-matches; foundry cells are also COVERED.
- STALE->RERUN: rerun on the shipped extraction.
- NONE->NEW: new alive bench.

| block | sha8 | verdict | function evidence | note |
|---|---|---|---|---|
| atb_grp | b3bced7a | NONE->NEW | scratch/v6/mod05-wired/bench/atb_casbias/atb_grp.log | SEL=1: BUS 1.18 V from NODE 1.2 V via 1k/100k; SEL=0: BUS 0.4 uV. |
| atb_leaf_f | f1b2f8d8 | NONE->NEW | scratch/v6/mod05-wired/bench/atb_casbias/atb_leaf_f.log | SEL=1: BUS 1.17 V; SEL=0: 0.4 uV. |
| atb_leaf_s | d4ac27a2 | NONE->NEW | scratch/v6/mod05-wired/bench/atb_casbias/atb_leaf_s.log | SEL=1: BUS 1.10 V; SEL=0: 0.3 uV. |
| atb_pad | 2e3e49a9 | NONE->NEW | scratch/v6/mod05-wired/bench/atb_casbias/atb_pad.log | SEL=1: BUS 1.18 V; SEL=0: 16 nV. NOTE v5 shipped the bare atb_pad 2e3e49a9 without the INT-37 LVPWELL (main now holds 05d3b266, LVPWELL-only XOR per scratch/reviews/rc_audit/results/int37/publish-2026-12-01.txt). |
| gf180mcu_fd_io__asig_5p0 | a2fe7114 | COVERED | foundry IO cell | unmodified gf180mcu_fd_io cell inside packaging-assembly. |
| gf180mcu_fd_io__bi_24t | a2fe7114 | COVERED | foundry IO cell | unmodified foundry cell. |
| gf180mcu_fd_io__in_c | a2fe7114 | COVERED | foundry IO cell | unmodified foundry cell. |
| gf180mcu_fd_io__in_s | n/a (fou | COVERED | foundry IO cell | read directly from the PDK library GDS. |
| iso_clamp | 0bdd7231 | COVERED | projects/programmable_transceiver_platform/analog/island_support/generated/iso-family/iso-sims.json | iso-sims (delay/hold/LO load) on the pex the shipped GDS matches. |
| iso_clamp_x4 | 0737c80a | COVERED | projects/programmable_transceiver_platform/analog/island_support/generated/iso-family/iso-sims.json | as iso_clamp. |
| iso_pd | 8cc3a979 | COVERED | projects/programmable_transceiver_platform/analog/island_support/generated/iso-family/iso-sims.json | as iso_clamp. |
| pad_hspad | 5aeefe39 | COVERED | projects/programmable_transceiver_platform/analog/pads/generated/stress-safe-families/wired-receive-hs/pc47-hspad-a6.json | PC row record (ngspice electrical/ESD limits) on the shipped sha. |
| pad_refpad | 70ef5655 | COVERED | projects/programmable_transceiver_platform/analog/pads/generated/stress-safe-families/reference/pc75-refpad-a1.json | PC row record on the shipped sha. |
| pad_rf_pair | 973a20c9 | COVERED | projects/programmable_transceiver_platform/analog/pads/generated/stress-safe-families/rf-pair/pc84-rfpair-r4.json | PC row record on the shipped sha. |
| pad_single_leg | 82ab5bdf | COVERED | projects/programmable_transceiver_platform/analog/pads/generated/stress-safe-families/single-leg/pc74-singleleg-s2.json | PC row record on the shipped sha. |
| pad_tlp | 0dc009e3 | COVERED | none (passive ESD test site) | TLP characterisation site: diodes/clamp only, no circuit function beyond LVS; DRC+LVS on the shipped sha. |
| pad_txpad | 2fb2bc55 | COVERED | projects/programmable_transceiver_platform/analog/pads/generated/stress-safe-families/wired-transmit/pc72-txpad-a16.json | PC-72 (termination, pad C, leakage, CDM) on the shipped sha; EM B100 miss recorded there. |
| pt_aosc | 62f0a72c | COVERED | projects/programmable_transceiver_platform/analog/timing/generated/aosc-evidence.json |  |
| pt_bb_tap | d963c97e | DERIVED-OK | projects/programmable_transceiver_platform/analog/rf_rx/generated/bb_tap-evidence.json | evidence simulated schematic f3e39c8c and extraction a001bfd8 (gain equal); shipped differs from the schematic only by 4 antenna diodes on control inputs. XOR vs pre-INT37 c07f6304: only 204/0. |
| pt_cdr | c196e0ba | DERIVED-OK | projects/programmable_transceiver_platform/analog/wired_rx/generated/cdr-evidence.json | evidence on 2f03773b; XOR shipped vs 2f03773b: only 204/0 LVPWELL (7 polys), INT-37 diode_lvpwell_fix. Evidence status notes closed loop with the ring not done (WRX-01 open item). |
| pt_clk_obs16 | fcc69e7a | NONE->NEW | scratch/v6/mod05-wired/bench/clk_obs16/*.log | no function record existed. New ngspice bench on clk_obs16.ext.spice, tt 27 C 3.3 V, 5 pF: IN5 100 MHz /2 -> 20.0 ns period, IN9 /2 -> 54 ns (select works), /8 toggles full rail; negative: EN=0 -> OUT tristate 1.64 V no edges; IN0 (off) -> no edges. XOR vs pre-INT37 2f547894: only 204/0. |
| pt_clockmux | 69167133 | DERIVED-OK | projects/programmable_transceiver_platform/analog/timing/generated/clockmux-evidence.json | evidenced clockmux.ext.spice (ee5c48e4) + 25 ASM-10 port antenna diodes (VSS anode, reverse biased) + LVPWELL (XOR vs pre-INT37 b9ae952d: only 204/0). Transistors identical. |
| pt_core_bias_wired | 5901ab63 | NONE->NEW | scratch/v6/mod05-wired/bench/core_bias_wired/ | Magic extraction of shipped bytes; 10 uA into ROOT_REF, dist_en/ON/EN high: BIAS_cdr and BIAS_ctle 10.11 uA, others 2 pA; EN low -> 2 pA; dist_en low -> 2.75 nA and trunk moves 1.98 -> 2.70 V. Bandgap/biasgen not exercised (ena 0; covered by core_support evidence). |
| pt_detect | 3a2fd19e | DERIVED-OK | projects/programmable_transceiver_platform/analog/wired_rx/generated/detect-evidence.json | evidence on c468072e; XOR: only 204/0 LVPWELL (14 polys). |
| pt_digital_macro | 77f10d5f | COVERED | projects/programmable_transceiver_platform/integration/release/notes-wired.md item 5 | GLS PASS 3808/3808 on GDS 77f10d5f; HL-06 timing erratum stands. |
| pt_obs_pre4 | b4bd98f4 | NONE->NEW | scratch/v6/mod05-wired/bench/obs_pre4/ | tt 27 C: 500 MHz in -> 8.0 ns out period (/4), full rail; EN=0 -> no edges. |
| pt_pll_ring | cb629576 | COVERED | projects/programmable_transceiver_platform/analog/timing/generated/pll_ring-evidence.json | evidence names the shipped sha. |
| pt_pll_vreg2 | 5a6cd14d | COVERED | projects/programmable_transceiver_platform/analog/pll_vreg/evidence/pll_vreg2-r2-tones.json | evidence names the shipped sha. |
| pt_prescale | c4b0a142 | COVERED | projects/programmable_transceiver_platform/analog/timing/generated/prescale-evidence.json |  |
| pt_ptrim | 6a758708 | COVERED | projects/programmable_transceiver_platform/analog/wired_rx/generated/ptrim-layout.json (publish_2026_11_24) | record ties 6a758708 to ptrim.rc.spice and the TIM-30/34 chain result (3.24 Gb/s ss/3.50 V 0/112). MANIFEST: full 28-point matrix on r12c not run. |
| pt_refvcm | bd3f5a0b | COVERED | projects/programmable_transceiver_platform/analog/core_support/evidence/core_support_evidence.json | evidence and ext committed together (cdb70974). |
| pt_ring_osc | 9904bb1b | DERIVED-OK | projects/programmable_transceiver_platform/analog/timing/generated/ring_osc-benchpass.json + scratch/v6/mod05-wired/bench/ring_osc/ | benchpass decks ran ring_osc.ext.spice 9041e3b1 = shipped extraction; rerun here reproduces exactly (nom 19.00 ns/5 periods, ss32/3.15 24.26, ff22/3.35 15.71 ns); negative EN=0: no oscillation. XOR vs 56ccbc65: only 204/0 (1 poly). |
| pt_slicer | 6119d790 | DERIVED-OK | projects/programmable_transceiver_platform/analog/wired_rx/generated/slicer-evidence.json | transistors identical to the benched cell; differences are antenna diodes, DCF taps, LVPWELL (slicer-publish.json). |
| pt_txpad_bias | 5f2f353f | COVERED | projects/programmable_transceiver_platform/analog/core_support/evidence/core_support_evidence.json | evidence and ext committed together (cdb70974). |
| pt_usb_txdrv | 0a9aaf5f | COVERED | projects/programmable_transceiver_platform/analog/wired_tx/generated/usbdrv-evidence.json |  |
| pt_vco_replica | 49f38c27 | DERIVED-OK | projects/programmable_transceiver_platform/analog/timing/generated/vco_replica-evidence.json | shipped = published + DCF substrate taps; device netlist identical to the evidenced extraction. |
| pt_wiredtx8 | d5005e37 | COVERED | scratch/v4/wtx08/wtx08-v4sim.json | R+C sim of the shipped d5005e37 with real ring and pad (known answer + negative control). Alive (ss/ff pass); tt 2.5/3.24 Gb/s errors = WTX-08 erratum. XOR vs pre-INT37 f1bfedf7: only 204/0. |
| pt_wordclk | 12a77fa4 | COVERED | projects/programmable_transceiver_platform/analog/timing/generated/wordclk-evidence.json |  |
| pt_wrx_cap | ed0d1698 | DERIVED-OK | projects/programmable_transceiver_platform/analog/wired_rx/generated/wrx_cap-evidence.json | evidence on 9c0afef1; XOR: only 204/0 LVPWELL (21 polys). Evidence lists full-rate ss misses (TIM-35 erratum), unchanged. |
| pt_wtx_hsbias | b52edcb9 | STALE->RERUN | scratch/v6/mod05-wired/bench/hsbias/sweep.json | old evidence named gds 13abd98e; rerun of sim_hsbias.sweep on the shipped-matched extraction: monotonic at tt/ss/ff, full scale 0.580/0.709/0.506 V (tt identical to the record 0.5796), EN=0 -> HS_PBIAS = VDD, 1.6e-10 A (negative control). |
| selected_host_output | a2fe7114 | COVERED | foundry bi_24t copy (pads/placement_audit.py) | renamed foundry bidirectional cell inside packaging-assembly. |
| term_buffer | 4eeffd1a | COVERED | scratch/v5/wtx08/REPORT.md (Gate 3, R+C 4eeffd1a, tbuf/) | function bench on shipped bytes (known answer tt REF 1.65 V MAIN 3.45 mV). Known erratum WTX-12: ss 3.15 V MAIN+POST 48.5 mV vs 16.5 mV limit. |
| tx_interlock | a2fe7114 | NONE->NEW | scratch/v6/mod05-wired/bench/tx_interlock/tt.log | DC truth table on the extracted netlist: MAIN -> EN_MAIN, MAIN+POST -> both, +TMDS -> CONFLICT=1 and all EN 0, TERM -> EN_TERM; negatives SUPPLY_OK=0 / RESET=1 / QUALIFIED=0 -> all EN 0, VALID 0. |
| tx_steer | e445a676 | COVERED | projects/programmable_transceiver_platform/analog/pads/generated/steering-buffer-compact/equivalence.json | equivalence bench simulates physical.spice, which the shipped GDS LVS-matches; tpd 600 ps tt. |
| wtx8_casbias | 23d28176 | NONE->NEW | scratch/v6/mod05-wired/bench/atb_casbias/casbias.log | CB_EN=1: CASCODE 2.92 V, 434 uA; CB_EN=0: CASCODE 3.30 V (off), 3 nA. |
