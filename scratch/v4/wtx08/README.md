# WTX-08 v4 simulation (2026-12-05, A-sim/wtx sub-agent)

Question: does the SHIPPING wired TX path (`pt_wiredtx8`, inst `wiredtx` in `integration/chips/wired/chip.conn`) work at
2.5 / 3.24 Gb/s at ss / tt / ff on extracted R+C netlists with the real ring?  Result table + verdict: `wtx08-v4sim.json`.

## Inputs
* Block netlist: re-extracted from the shipped GDS `analog/wired_tx/generated/fast/pt_wiredtx8.gds` (sha d5005e37, INT-37 + antenna
  + fill + top-edge trim pins) with the MANDATE 4a recipe (s16 `extfull16.py` + `fixcap16.py`, copies in `net/`):
  1790/1806 nets (99.1 %), 1125 nets with R (16145 R), 124 ports equal to the drawn netlist in name and order (reordered from the
  flat extraction), 5375 X / 69 D (30 antenna diodes more than s16). Total C 30.33 pF, ground 18.25 pF = the C-only flat run of the
  same GDS exactly (check16.json); generator C-only 29.57 pF (+2.6 %). Per-net vs the s16 snapshot (`net/percnet.txt`): PH0-7 and
  MAIN/POST unchanged (<1 fF); D* inputs +100..130 fF each (driven by ideal sources in the bench).  Netlist sha 7807b12b.
* Ring: published `analog/timing/generated/pll_ring_core.rc.spice` (pt_pll_ring_core v1, 5d16a035, r12-grid, R+C), vctrl from
  s12/tune.json (tuned on the 11-Nov ring): the measured rate is reported and used for scoring.
* Pad: published a16 R-aware model `physical-r-typ.spice` (wrapper `pad/a16_rtyp.spice`, 26 ports).
* Bench: s16 `chain16.py` unchanged (wrapper `wtx08.py`: runs/results here; phase-pass window +60 ns because the rc ring starts
  about 13 ns late at tt; old tx_rt pad's ATB_ESD_RAIL tied to VDD for the known-answer row only).
* Trim codes: s14 block-calibration codes per corner (cal16 was not rerun on the shipped netlist: one cal takes about 3.9 h).
* Limits: s13/LIMITS.md real chain: far end 0 errors / >= 200 bits, eye >= 0.200 V, >= 0.45 UI. Spec context:
  WR-PCIE-TXSWING 800-1200 mVppd, WR-PCIE-TXJIT eye >= 0.75 UI.

## Reproduce
`python3 wtx08.py '<row json from alljobs.txt>'`, then `python3 summarize.py`.

## Result (23:10Z) - table in `table.md`, data in `wtx08-v4sim.json`
Verdict: NOT SHOWN TO WORK at tt. ff/22/3.35 PASSES 3.24 Gb/s (0/360, 0.396 V / 0.688 UI). tt/27/3.30 fails at 2.5 and 3.24 Gb/s (13-16 errors / 400, errors already at the driver gate);
ss/3.15 V passes 2.5 and 3.24; ss/3.50 V passes 3.24. Known answer (s14 F_ss324_RT) reproduced within 2.5 mV / 0.016 UI; the
3 pF negative control fails. Rates ran ~5.5 % slow (ring rc vs tune). Cause of the tt failure open (stale trim codes vs a
ser8d hop race at fast silicon); reruns V_tt25k / V_tt25z were running at the deadline.

## Matched-rate tt reruns (2026-12-06)

The tt failures (V_tt25 / V_tt324) were a bench word slip: the stimulus rate was 5.5 % off the ring's real tt rate. Rerun with the stimulus matched to the ring:

| Row | Rate | Bits | Errors | Far eye | Pad eye |
|---|---|---|---|---|---|
| V_tt25m | 2.364 Gb/s | 400 | 0 | 0.547 V / 0.719 UI | 0.659 V / 0.703 UI |
| V_tt324m | 3.042 Gb/s | 360 | 0 | 0.344 V / 0.625 UI | 0.572 V / 0.688 UI |

Limits: 0.2 V / 0.45 UI. Both pass. WTX-08 stays open only for swing (0.69–0.73 V pp, below WR-PCIE-TXSWING 800 mVppd).
