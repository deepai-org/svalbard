# WRX-01 v5 Item 2: root-cause diagnosis (A-wrx01, 2026-12-06)

**Verdict: BENCH.** The v4 runaway from zero or negative residuals is caused by the PD stand-in in the v4 bench.
It is not caused by RTL. With the stand-in fixed, the v4 tt runaway case locks.

**Not RTL. No pt_core patch is needed.**

**Residual (OPEN, analog or bench, not RTL):** ss/3.15 V at 2.4 Gb/s still does not lock with the fixed stand-in.
The votes are now balanced or UP-leaning, yet the ring still drifts slow.

## RTL excluded

- The CDR votes never pass through pt_core. The path is `pt_wrx_cap` UP/DN -> iso -> `CDR_UP/DN` -> `pt_cdr` UPk/DNk and the ring FUk/FDk (`chip.conn`).
- pt_core (`rtl/pt_wrx_ctl.sv`) drives only the FLL `c_cdr_fup/fdn`.
- The v4 bench (`svalbard-v4s/scratch/v4/wrx01/cl4.py`) contains no RTL at all.

## A. Vote pairing probe (`pipe_probe.py`, `probe.json`)

Method: the v4 `cl4.py` retiming/vote network was copied verbatim. It was driven with ideal clocks and an independent random bit per sample slot. Each vote's raw XOR was then correlated against every slot pair; each vote matched one pair with 100 % agreement.

The pairing defect:
- `dn1` = `e1[m-1] ^ d2[m-2]`, 7 half-UI apart.
- `dn3` = `e3[m-3] ^ d0[m-1]`, 9 half-UI apart.
- The other 6 votes pair adjacent samples (1 half-UI apart).

The cause is that `d0..e1` and `d2..e3` reach the c-stage from different ring cycles. By contrast, silicon `capture.py pd()` uses one aligned octet, with `DN3 = OP7 ^ O0`.

Effect with a known phase on PRBS7:

| Stand-in | Clock late (correct result: UP only) | Clock early |
|---|---|---|
| v4 | UP 1.36, DN 0.67 | DN 1.26 |
| Fixed (one extra qck-high latch on `d0..e1`) | UP 1.35, DN 0.005 | DN 1.32 |

The silicon PD's own gate, `pd_ok`, requires DN < 0.02 when the clock is late. The v4 stand-in fails that gate.

## B. Stand-in closed around an ideal VCO, no circuit (`spice_loop.py`, `spice_loop.json`)

Setup: v4 gains (+1290/-950 ppm per leg, 3 ppm/vote), line +300 ppm.

| Start residual (ppm) | -5000 | -3000 | -2000 | -1500..+2000 | +3000 | +5000 |
|---|---|---|---|---|---|---|
| v4 stand-in | -6979 | -4727 | -3460 | lock | fail | fail |
| Fixed stand-in | -5192 (stays) | -2996 (stays) | lock | lock | fail | fail |

- Starting slow, the v4 stand-in alone drives an ideal VCO further slow. Votes are UP 0.08-0.22 and DN 1.07-1.20. This is the v4 circuit signature: UP 0.08-0.24, DN 1.00-1.17.
- The fixed stand-in only shows a finite pull-in range of about ±2000-3000 ppm. It never runs away.
- Negative controls fail as required for both variants: UP/DN swapped locks on the edge (0.01-0.06 UI), and votes off holds -1000 ppm.

## C. The v4 circuit bench with only the stand-in fixed (`circ/` = PDFIX=1, `circ_v4/` = reproduction)

The bench is `cl4.py` from svalbard-v4s, unchanged except `PDFIX`. Everything else matches v4 round 6: env `RINGNL=ext NB=ext SAMP=beh CQR=6k KLU UIC TMAX=4p`, R+C pt_cdr r13, C-only ring, and the same calibrated start VCTRL.

| Case | v4 (`circ_v4` reproduction = v4 record) | PDFIX=1 |
|---|---|---|
| L6_tt_2g5_m (residual +319 ppm) | 13/804 errors, end -2656 ppm, UP 0.18 / DN 1.05 (reproduced exactly) | **0/804 errors, end +116 ppm, phase 0.51 UI, pk-pk 0.21 UI, UP 0.47 / DN 0.28: PASS** |
| L6_ss_2g4_p (ss 3.15, +308 ppm) | 15/768, -3849 ppm, DN 1.00 | 21/768, -1974 ppm, UP 0.57 / DN 0.32: fail |
| L6_ss_2g4_m (ss 3.15, -1959 ppm) | 21/768, -6926 ppm, DN 1.16 | 13/768, -4355 ppm, UP 0.21 / DN 0.19: fail |

At ss 3.15 V the DN-dominant signature is gone, but the ring still drifts slow under UP-leaning votes. That cannot be the stand-in pairing.

Candidates, none tested here:
- ss 3.15 ring near its VCTRL / OTA compliance top.
- Weak integral UP authority (about 1.4 uV/vote, with DN below the ripple floor in v4).
- A remaining stand-in timing effect at 600 MHz (CQR 6k = 240 ps against a 1.67 ns cycle).

## Disposition

- **WRX-01 runaway cause: BENCH.** There is no RTL patch, and nothing enters the Item 1 re-harden. The fallback stands for ss 3.15: the v4 erratum, the bring-up FLL aim rule (`cfg_fll_loss != 0`), and the ss 2.4 Gb/s derating.
- The v4 register statement "runs away from residual <= 0" is a bench artifact at tt.
- ss 3.15 V remains unproven.
- The Item 3 gate "WRX-01 closed loop no worse than v4 on the new ring" must re-run with `PDFIX=1`.
- Not run: ss 3.50 and ff with PDFIX, the extracted silicon PD in the loop, and longer runs.
- No requirement was weakened.
