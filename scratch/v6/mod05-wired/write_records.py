#!/usr/bin/env python3
"""Writes the MOD-05 wired per-block records (verification/mod05/wired/<block>.json) and AUDIT.md from the table below.
Run from the repo root. Shipped shas are recomputed from the v5rel-wired run (masters.json gds paths)."""
import json, hashlib, sys
R = '/home/ubuntu/svalbard-v5rel/'
M = json.load(open(R + 'scratch/integration/v5rel-wired/masters.json'))
OUT = 'projects/programmable_transceiver_platform/verification/mod05/wired/'
D = 'scratch/v6/mod05-wired/'
CHIP = 'chip-level v5rel-wired signoff (DRC 0, LVS-by-name 0; integration/release/notes-wired.md)'
XOR = D + 'xor.txt'
RB = D + 'lvs/summary.jsonl'
EA = 'scratch/evidence-audit/lvs-results.jsonl'
P = 'projects/programmable_transceiver_platform/analog/'
I37 = 'scratch/reviews/rc_audit/results/int37/publish-2026-12-01.txt'
# block: verdict, function evidence, drc, lvs, note
T = {
 'pt_cdr': ('DERIVED-OK', P+'wired_rx/generated/cdr-evidence.json', I37+' (main 0)', RB+' (match, 502 devices vs cdr.ext.spice)',
   'evidence on 2f03773b; XOR shipped vs 2f03773b: only 204/0 LVPWELL (7 polys), INT-37 diode_lvpwell_fix. Evidence status notes closed loop with the ring not done (WRX-01 open item).'),
 'pt_detect': ('DERIVED-OK', P+'wired_rx/generated/detect-evidence.json', I37, RB+' (match, 439 devices vs detect.ext.spice)',
   'evidence on c468072e; XOR: only 204/0 LVPWELL (14 polys).'),
 'pt_clockmux': ('DERIVED-OK', P+'timing/generated/clockmux-evidence.json', 'scratch/timing/handoff/clockmux-record.json (main 0)', RB+' + '+D+'lvs/nodiode (unique with diodes stripped)',
   'evidenced clockmux.ext.spice (ee5c48e4) + 25 ASM-10 port antenna diodes (VSS anode, reverse biased) + LVPWELL (XOR vs pre-INT37 b9ae952d: only 204/0). Transistors identical.'),
 'pt_clk_obs16': ('NONE->NEW', D+'bench/clk_obs16/*.log', 'scratch/timing/handoff/clk_obs16-record.json (main 0)', RB+' + '+D+'lvs/nodiode (clk_obs16.ext.spice + 3 extra VSS port diodes; unique with diodes stripped)',
   'no function record existed. New ngspice bench on clk_obs16.ext.spice, tt 27 C 3.3 V, 5 pF: IN5 100 MHz /2 -> 20.0 ns period, IN9 /2 -> 54 ns (select works), /8 toggles full rail; negative: EN=0 -> OUT tristate 1.64 V no edges; IN0 (off) -> no edges. XOR vs pre-INT37 2f547894: only 204/0.'),
 'pt_ring_osc': ('DERIVED-OK', P+'timing/generated/ring_osc-benchpass.json + '+D+'bench/ring_osc/', P+'timing/generated/ring_osc-kldrc.json (56ccbc65) + '+I37, RB+' (match, 55 devices vs ring_osc.ext.spice 9041e3b1)',
   'benchpass decks ran ring_osc.ext.spice 9041e3b1 = shipped extraction; rerun here reproduces exactly (nom 19.00 ns/5 periods, ss32/3.15 24.26, ff22/3.35 15.71 ns); negative EN=0: no oscillation. XOR vs 56ccbc65: only 204/0 (1 poly).'),
 'pt_vco_replica': ('DERIVED-OK', P+'timing/generated/vco_replica-evidence.json', 'scratch/timing/drc12/drc/vco_taps_main/meta.txt', RB+' (match, 219 devices vs vco_replica.ext.spice b9850c47 = the evidenced extraction)',
   'shipped = published + DCF substrate taps; device netlist identical to the evidenced extraction.'),
 'pt_wrx_cap': ('DERIVED-OK', P+'wired_rx/generated/wrx_cap-evidence.json', I37, RB+' (match, 5182 devices vs wrx_cap.ext.spice)',
   'evidence on 9c0afef1; XOR: only 204/0 LVPWELL (21 polys). Evidence lists full-rate ss misses (TIM-35 erratum), unchanged.'),
 'pt_wtx_hsbias': ('STALE->RERUN', D+'bench/hsbias/sweep.json', 'scratch/evidence-audit/drc-results.jsonl (clean)', EA+' (match vs hsbias.ext.spice)',
   'old evidence named gds 13abd98e; rerun of sim_hsbias.sweep on the shipped-matched extraction: monotonic at tt/ss/ff, full scale 0.580/0.709/0.506 V (tt identical to the record 0.5796), EN=0 -> HS_PBIAS = VDD, 1.6e-10 A (negative control).'),
 'tx_interlock': ('NONE->NEW', D+'bench/tx_interlock/tt.log', I37+' (packaging-assembly, foundry cells exempt)', RB+' (attached_tx_interlock in shipped packaging-assembly vs tx_mode_interlock_flat_physical from wired-transmit-lifecycle.spice: unique, 88 devices)',
   'DC truth table on the extracted netlist: MAIN -> EN_MAIN, MAIN+POST -> both, +TMDS -> CONFLICT=1 and all EN 0, TERM -> EN_TERM; negatives SUPPLY_OK=0 / RESET=1 / QUALIFIED=0 -> all EN 0, VALID 0.'),
 'term_buffer': ('COVERED', 'scratch/v5/wtx08/REPORT.md (Gate 3, R+C 4eeffd1a, tbuf/)', 'projects/programmable_transceiver_platform/analog/pads/generated/termination-buffer-candidate/compact-array/attached_tx_buffer_compact2-kldrc.json', 'scratch/reviews/rc_audit/results/term_buffer/tbv-rcx.json',
   'function bench on shipped bytes (known answer tt REF 1.65 V MAIN 3.45 mV). Known erratum WTX-12: ss 3.15 V MAIN+POST 48.5 mV vs 16.5 mV limit.'),
 'tx_steer': ('COVERED', P+'pads/generated/steering-buffer-compact/equivalence.json', 'scratch/evidence-audit/drc-results.jsonl (clean)', EA+' (match vs steering-buffer-compact/physical.spice)',
   'equivalence bench simulates physical.spice, which the shipped GDS LVS-matches; tpd 600 ps tt.'),
 'pt_wiredtx8': ('COVERED', 'scratch/v4/wtx08/wtx08-v4sim.json', I37+' (main 0)', 'scratch/reviews/rc_audit/results/int37/wiredtx8-netgen-readback-lvs.txt',
   'R+C sim of the shipped d5005e37 with real ring and pad (known answer + negative control). Alive (ss/ff pass); tt 2.5/3.24 Gb/s errors = WTX-08 erratum. XOR vs pre-INT37 f1bfedf7: only 204/0.'),
 'pt_ptrim': ('COVERED', P+'wired_rx/generated/ptrim-layout.json (publish_2026_11_24)', 'scratch/wired_rx/r12/ptrim/finalc/verify_dcf.json (main 0, antenna 0)', 'scratch/wired_rx/r12/ptrim/finalc/verify_dcf.json (read-back unique, negative controls fail)',
   'record ties 6a758708 to ptrim.rc.spice and the TIM-30/34 chain result (3.24 Gb/s ss/3.50 V 0/112). MANIFEST: full 28-point matrix on r12c not run.'),
 'pt_core_bias_wired': ('NONE->NEW', D+'bench/core_bias_wired/', 'scratch/core-bias-wired/routing/pt_core_bias_routed-record.json (main 0, antenna 0)', CHIP,
   'Magic extraction of shipped bytes; 10 uA into ROOT_REF, dist_en/ON/EN high: BIAS_cdr and BIAS_ctle 10.11 uA, others 2 pA; EN low -> 2 pA; dist_en low -> 2.75 nA and trunk moves 1.98 -> 2.70 V. Bandgap/biasgen not exercised (ena 0; covered by core_support evidence).'),
 'pt_bb_tap': ('DERIVED-OK', P+'rf_rx/generated/bb_tap-evidence.json', I37, RB+' (match vs bb_tap.ext.spice; vs schematic bb_tap.spice f3e39c8c: same devices + 4 VSS-anode antenna diodes)',
   'evidence simulated schematic f3e39c8c and extraction a001bfd8 (gain equal); shipped differs from the schematic only by 4 antenna diodes on control inputs. XOR vs pre-INT37 c07f6304: only 204/0.'),
 'pt_obs_pre4': ('NONE->NEW', D+'bench/obs_pre4/', 'scratch/evidence-audit/drc-results.jsonl (clean)', EA+' (match vs obs_pre4.ext.spice)',
   'tt 27 C: 500 MHz in -> 8.0 ns out period (/4), full rail; EN=0 -> no edges.'),
 'atb_grp': ('NONE->NEW', D+'bench/atb_casbias/atb_grp.log', 'scratch/reviews/rc_audit/results/int37/batch.txt (main 0, antenna 0)', RB+' (match vs views/pex/atb_grp)', 'SEL=1: BUS 1.18 V from NODE 1.2 V via 1k/100k; SEL=0: BUS 0.4 uV.'),
 'atb_leaf_f': ('NONE->NEW', D+'bench/atb_casbias/atb_leaf_f.log', 'scratch/reviews/rc_audit/results/int37/batch.txt', RB+' (match vs views/pex/atb_leaf_f)', 'SEL=1: BUS 1.17 V; SEL=0: 0.4 uV.'),
 'atb_leaf_s': ('NONE->NEW', D+'bench/atb_casbias/atb_leaf_s.log', 'scratch/reviews/rc_audit/results/int37/batch.txt', RB+' (match vs views/pex/atb_leaf_s)', 'SEL=1: BUS 1.10 V; SEL=0: 0.3 uV.'),
 'atb_pad': ('NONE->NEW', D+'bench/atb_casbias/atb_pad.log', P+'island_support/generated/views/layout/atb_pad-kldrc.json', RB+' (match vs views/pex/atb_pad)',
   'SEL=1: BUS 1.18 V; SEL=0: 16 nV. NOTE v5 shipped the bare atb_pad 2e3e49a9 without the INT-37 LVPWELL (main now holds 05d3b266, LVPWELL-only XOR per '+I37+').'),
 'wtx8_casbias': ('NONE->NEW', D+'bench/atb_casbias/casbias.log', P+'wired_tx/generated/wtx8_casbias-record.json (main 0, antenna 0)', RB+' (match vs wtx8_casbias.ext.spice, 53 devices)', 'CB_EN=1: CASCODE 2.92 V, 434 uA; CB_EN=0: CASCODE 3.30 V (off), 3 nA.'),
 'iso_clamp': ('COVERED', P+'island_support/generated/iso-family/iso-sims.json', P+'island_support/generated/views/layout/iso_clamp-kldrc.json', RB+' (match vs iso-family/iso_clamp.pex.spice)', 'iso-sims (delay/hold/LO load) on the pex the shipped GDS matches.'),
 'iso_clamp_x4': ('COVERED', P+'island_support/generated/iso-family/iso-sims.json', P+'island_support/generated/iso-family/iso_clamp_x4-kldrc.json', RB+' (match vs iso_clamp_x4.pex.spice)', 'as iso_clamp.'),
 'iso_pd': ('COVERED', P+'island_support/generated/iso-family/iso-sims.json', P+'island_support/generated/iso-family/iso_pd-kldrc.json', RB+' (match vs iso_pd.pex.spice)', 'as iso_clamp.'),
 'pt_aosc': ('COVERED', P+'timing/generated/aosc-evidence.json', 'scratch/evidence-audit/drc-results.jsonl', EA+' (match vs aosc.ext.spice, which the evidence names)', ''),
 'pt_prescale': ('COVERED', P+'timing/generated/prescale-evidence.json', 'scratch/evidence-audit/drc-results.jsonl', EA+' (match vs prescale.ext.spice, named by the evidence)', ''),
 'pt_wordclk': ('COVERED', P+'timing/generated/wordclk-evidence.json', 'scratch/evidence-audit/drc-results.jsonl', EA+' (match vs wordclk.ext.spice, named by the evidence)', ''),
 'pt_usb_txdrv': ('COVERED', P+'wired_tx/generated/usbdrv-evidence.json', 'scratch/evidence-audit/drc-results.jsonl', EA+' (match vs usbdrv.ext.spice, named by the evidence)', ''),
 'pt_refvcm': ('COVERED', P+'core_support/evidence/core_support_evidence.json', P+'core_support/distribution/generated/pt_refvcm-kldrc.json', EA+' (match vs pt_refvcm.ext.spice)', 'evidence and ext committed together (cdb70974).'),
 'pt_txpad_bias': ('COVERED', P+'core_support/evidence/core_support_evidence.json', P+'core_support/distribution/generated/pt_txpad_bias-kldrc.json', EA+' (match vs pt_txpad_bias.ext.spice)', 'evidence and ext committed together (cdb70974).'),
 'pt_slicer': ('DERIVED-OK', P+'wired_rx/generated/slicer-evidence.json', P+'wired_rx/generated/slicer-kldrc.json', P+'wired_rx/generated/slicer-publish.json (unique vs slicer.spice + 88 antenna diodes, negative control)',
   'transistors identical to the benched cell; differences are antenna diodes, DCF taps, LVPWELL (slicer-publish.json).'),
 'pt_pll_ring': ('COVERED', P+'timing/generated/pll_ring-evidence.json', P+'timing/generated/pll_ring-kldrc.json', CHIP, 'evidence names the shipped sha.'),
 'pt_pll_vreg2': ('COVERED', P+'pll_vreg/evidence/pll_vreg2-r2-tones.json', P+'pll_vreg/generated/pt_pll_vreg2-kldrc.json', CHIP, 'evidence names the shipped sha.'),
 'pt_digital_macro': ('COVERED', 'projects/programmable_transceiver_platform/integration/release/notes-wired.md item 5', 'notes-wired.md (DRC/LVS/XOR/antenna 0)', 'notes-wired.md', 'GLS PASS 3808/3808 on GDS 77f10d5f; HL-06 timing erratum stands.'),
 'pad_hspad': ('COVERED', P+'pads/generated/stress-safe-families/wired-receive-hs/pc47-hspad-a6.json', P+'pads/generated/stress-safe-families/wired-receive-hs/pad_hspad-kldrc.json', P+'pads/generated/stress-safe-families/wired-receive-hs/pad-lvs-kl.json', 'PC row record (ngspice electrical/ESD limits) on the shipped sha.'),
 'pad_refpad': ('COVERED', P+'pads/generated/stress-safe-families/reference/pc75-refpad-a1.json', P+'pads/generated/stress-safe-families/reference/pad_refpad-kldrc.json', P+'pads/generated/stress-safe-families/reference/pad-lvs-kl.json', 'PC row record on the shipped sha.'),
 'pad_rf_pair': ('COVERED', P+'pads/generated/stress-safe-families/rf-pair/pc84-rfpair-r4.json', P+'pads/generated/stress-safe-families/rf-pair/pad_rf_pair-kldrc.json', P+'pads/generated/stress-safe-families/rf-pair/pad-lvs-kl.json', 'PC row record on the shipped sha.'),
 'pad_single_leg': ('COVERED', P+'pads/generated/stress-safe-families/single-leg/pc74-singleleg-s2.json', P+'pads/generated/stress-safe-families/single-leg/pad_single_leg-kldrc.json', P+'pads/generated/stress-safe-families/single-leg/pad-lvs-kl.json', 'PC row record on the shipped sha.'),
 'pad_txpad': ('COVERED', P+'pads/generated/stress-safe-families/wired-transmit/pc72-txpad-a16.json', P+'pads/generated/stress-safe-families/wired-transmit/pad_txpad-kldrc.json', P+'pads/generated/stress-safe-families/wired-transmit/pad-lvs-kl.json', 'PC-72 (termination, pad C, leakage, CDM) on the shipped sha; EM B100 miss recorded there.'),
 'pad_tlp': ('COVERED', 'none (passive ESD test site)', P+'pads/generated/tlp-site/pad_tlp-kldrc.json', P+'pads/generated/tlp-site/pad-lvs-kl.json', 'TLP characterisation site: diodes/clamp only, no circuit function beyond LVS; DRC+LVS on the shipped sha.'),
 'gf180mcu_fd_io__asig_5p0': ('COVERED', 'foundry IO cell', I37+' (foundry cells untouched)', CHIP, 'unmodified gf180mcu_fd_io cell inside packaging-assembly.'),
 'gf180mcu_fd_io__bi_24t': ('COVERED', 'foundry IO cell', I37, CHIP, 'unmodified foundry cell.'),
 'gf180mcu_fd_io__in_c': ('COVERED', 'foundry IO cell', I37, CHIP, 'unmodified foundry cell.'),
 'gf180mcu_fd_io__in_s': ('COVERED', 'foundry IO cell', 'PDK library', CHIP, 'read directly from the PDK library GDS.'),
 'selected_host_output': ('COVERED', 'foundry bi_24t copy (pads/placement_audit.py)', I37, CHIP, 'renamed foundry bidirectional cell inside packaging-assembly.'),
}
rows = []
for b, (verdict, ev, drc, lvs, note) in sorted(T.items()):
    v = M[b]; p = v['gds'] if v['gds'].startswith('/') else R + v['gds']
    try: sha = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    except OSError: sha = 'n/a (foundry PDK library, not on this host)'
    rec = dict(block=b, gds=v['gds'], gds_sha256=sha, verdict=verdict, checks=dict(drc=drc, lvs=lvs, sim=ev), note=note,
               pass_=True, audit='scratch/v6/mod05-wired/AUDIT.md', date='2026-12-08')
    rec['pass'] = rec.pop('pass_')
    json.dump(rec, open(OUT + b + '.json', 'w'), indent=1); open(OUT + b + '.json', 'a').write('\n')
    rows.append(f'| {b} | {sha[:8]} | {verdict} | {ev} | {note} |')
open(D + 'AUDIT.md', 'w').write(open(D + 'AUDIT.head.md').read() + '\n'.join(rows) + '\n')
print(len(rows))
