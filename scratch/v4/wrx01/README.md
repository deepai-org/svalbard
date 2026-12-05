# WRX-01 v4 simulation: wired CDR closed loop on the published `pt_cdr` r13 (A-sim, 2026-12-05)

Result summary: `wrx01-v4sim.json` (built by `summ.py`), verdict in the register row WRX-01. Raw waveforms are not kept.

## Netlists
* `pt_cdr` r13: published `cdr.gds` (sha 2f03773b, = cdr-evidence.json) re-extracted R+C with the MANDATE 4a recipe
  (Magic flat full-coverage extresist + `scratch/wired_tx/s16/net/fixcap16.py` against the C-only extraction of the same
  flattened GDS; `xk/`): 172/173 signal nets with R (the miss is a parse artifact), 2152 R; ground C 9.594 -> 3.085 pF = C-only.
* Ring `pt_pll_ring` (published, `analog/timing/generated/`): closed loops on the **C-only** `pll_ring.ext.spice`;
  R+C `pll_ring.rc.spice` used for the open-loop frequency cross-check and a partial loop (see Limits).
* `pt_ptrim`: published C-only `ptrim.ext.spice`, codes 0. Samplers: behavioural (ideal S/H at the CKP pins, QCK = CKP0 as
  in `slicer.spice`), 40 fF capture clock-pin load per phase.

## Sequence (as built: `pfd_mode = 0`)
Ring PFD held by `pt_cdr` HOLD_PLL from enable. FLL stand-in: VCTRL held at a start value, then released and the votes
enabled (the RTL FLL steers FUP/FDN on the same node; its result is a start residual). Votes `UPk/DNk` drive both `pt_cdr`
`UPk/DNk` (integral) and the ring `FUk/FDk` (proportional, KP = 4, g = 7), as `chip.conn` (CDR_UP/CDR_DN). Alexander PD
stand-in of the capture (`sims.tb_cdr_ac3`), 3 extra ring cycles of vote latency. Line = 2.5 (2.4 at ss/3.15) Gb/s
+300 ppm, PRBS7, 200 mVppd. Rails tt 3.30 / ss 3.15 / ss 3.50 (trim) / ff 3.35 V, ring on VREG_CDR 2.95 / 2.69 / 3.02 / 3.01 V.

## Bench history (kept because each step changed the conclusion)
1. Round 1/2: start VCTRL from a C-only open-loop map: the ring settled 1.5-8 % off the line (the map was taken during
   start-up and the ring filter settles ~20 mV after release). All loops, positive and negative, slipped: no verdict.
2. Round 3: start VCTRL calibrated from two settled points per corner (Kvco, hold->settled offset; `vstart_cal3.json`).
   Loops phase-locked, open loop slipped; bit check invalid (behavioural sampler charge sharing).
3. Round 4: sampler master buffered. Gating round.

## Limits (stated in the register)
* Closed loop on the C-only ring with the R+C `pt_cdr` (coordinator ruling 2026-12-05): an R+C ring + R+C cdr loop runs
  2-6 ps/s on the loaded host (150 ns = 7-20 h).
* FLL not simulated: the start residual is placed by calibration (+-1000 ppm class).
* Run length 0.8 us (about 1180 checked bits after 0.3 us settle): no SSC, SJ, CID or mismatch runs.
4. Round 5: votes enabled at 250 ns on a settled ring (true FLL->vote hand-over), residual +-1000 ppm aims.
5. Round 6: = round 5 with ~170 ps sampler clock-to-Q (tests a PD-race hypothesis): results unchanged, hypothesis rejected.

## Results (`wrx01-v4sim.json`, `table.txt`; offset = ring vs line/4 just before the votes start)
| case | corner | rate | offset at vote-on | errors / bits | sample phase pk-pk (mean) | end f vs line | verdict |
|---|---|---|---|---|---|---|---|
| L6_tt_2g5_p | tt 3.30 | 2.5 +300 ppm | +2412 ppm | 0/804 | 0.33 UI (0.61) | +93 ppm | lock + track |
| L5_tt_2g5_p | tt 3.30 | 2.5 | +2419 | 0/804 | 0.32 (0.59) | +147 | lock + track |
| L4_tt_2g5 (votes at release) | tt 3.30 | 2.5 | release overshoot +5 % | 0/1180 | 0.35 (0.59) | +122 | lock + track |
| L6_ss350_2g5_m | ss 3.50 | 2.5 | +1905 | 0/804 | 0.30 (0.58) | +209 | lock + track |
| L5_ss350_2g5_p | ss 3.50 | 2.5 | +3830 | 0/804 | 0.28 (0.53) | -108 | lock + track |
| L4_ss350_2g5 | ss 3.50 | 2.5 | overshoot | 0/1180 | 0.31 (0.58) | -171 | lock + track |
| L6_tt_2g5_m | tt 3.30 | 2.5 | +319 | 13/804 | slips | -2656 | **runs away (DN)** |
| L6_ss_2g4_p / _m | ss 3.15 | 2.4 | +308 / -1959 | 15/768, 21/768 | slips | -3849 / -6926 | **runs away (DN)** |
| L6_neg_swap_tt (UP/DN swapped) | tt | 2.5 | +319 | 35/804 | locks on the data edge (mean 0.007) | +28 | fails, as required |
| L4_neg_open_tt (votes off) | tt | 2.5 | | 11/1184 | slips 0.995 | +1218 | fails, as required |

Vote injection (`votediff.json`, step minus idle twin, all 4 legs, KP 4, g 7): proportional +5161 / -3802 ppm (tt),
+5096 / -4275 ppm (ss 3.50) = 1290 / 950 and 1274 / 1069 ppm per leg, UP/DN ratio 1.36 (tt) / 1.19 (ss 3.50).
Integral (KP 0, 125 UP votes, tt): +0.18 mV on VCTRL = ~1.4 uV/vote = ~3 ppm/vote (r13 design ~5 uV/vote; the ring
filter C1 sits on VCTRL in pfd_mode 0); DN response below the +-0.5 mV ripple floor. No sf/fs, ff, per-leg or mismatch run.
Ring range (R+C `pll_ring.rc.spice`, VREG_CDR, BAND 1, 40 ns open loop): R+C runs 9-12 % slower than C-only at equal VCTRL;
max at VCTRL 2.2 V (OTA compliance top): ss 3.15 715 MHz, ss 3.50 805 MHz; tt 894 MHz at 1.6 V. 810 MHz (3.24 Gb/s
quarter rate) is not reachable at ss even trimmed.

## Verdict: DEGRADED (not shown robust)
* Works: lock, FLL->vote hand-over and tracking of a +300 ppm line at tt and ss 3.50 V, 2.5 Gb/s, when the loop starts
  with the ring >= ~+0.2 % fast (0 errors, 0.28-0.35 UI pk-pk wander, centred).
* Not shown: from residuals near zero or negative (tt +0.03 %, ss 3.15 +0.03 / -0.2 %) the vote loop runs away 0.3-0.7 %
  slow with DN-dominant votes and never recovers in 0.55 us. Reproduced in two bench variants; cause open (Alexander PD
  stand-in vs circuit). ss 3.15 V at 2.4 Gb/s was never seen to lock. ff and 3.24 Gb/s loops not run.
* Derating: slow dies cannot run 3.24 Gb/s quarter rate (ring range); the existing 2.4 Gb/s slow-die cap stands.
* Workarounds without a GDS change (bring-up): aim the FLL hand-over fast (cfg_fll_tol window shifted with a manual FUP pulse,
  cfg_fll_man_*), set cfg_fll_loss != 0 so the RTL FLL re-acquires a run-away; fallbacks per the register (FPGA
  oversampling, forwarded clock on AUX_CLK). No pin/outline-preserving circuit fix can be justified before the cause is known.
