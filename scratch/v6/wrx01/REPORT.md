# v6 Item 2: WRX-01 closed loop at ss 3.50 V (2026-12-08)

Bench `cl6.py` = v5 `circ/cl4.py` with PDFIX=1. Netlists: pt_cdr R+C `xk/cdr.rcfix.spice` (94f0adfa; from GDS 2f03773b, the shipped c196e0ba adds LVPWELL 204/0 only), pt_pll_ring C-only (512031ac; shipped GDS cb629576), pt_ptrim C-only (b9db34f5, codes 0), behavioural samplers. Line rate nominal +300 ppm, PRBS7.

**Bench bug fixed (G6 → G7):** v4/v5 enabled votes 225 ns after VCTRL release on an unsettled ring (overshoot, tau 35–85 ns), so every v5/G6 "residual" was mislabelled by about −6000 ppm (`N6_open`: −324 ppm at 150–250 ns, settles at −6630). G7 enables votes at 450 ns, reads the residual at 350–450 ns, and checks bits after 675 ns.

## ss 3.50 V, 2.4 Gb/s (settled residual at vote start)

| Residual | Run | Result | Errors / bits |
|---|---|---|---|
| −4950 ppm | 3.5 µs | LOCK after ~1.3 µs, end −71 ppm, 0.21 UI pk-pk | 0 / 2092 (1 µs run: 16 / 888) |
| −2310 ppm | 1 µs | LOCK, end +106 ppm, 0.25 UI | 0 / 892 |
| +557 ppm | 1 µs | LOCK, end −147 ppm, 0.30 UI | 0 / 892 |
| +3200 ppm | 1 µs | FAIL (+4042 ppm) | 17 / 892 |
| +5990 ppm | 3.5 µs | FAIL, drifts to +9017 ppm | 72 / 2112 |

Information corners (residual near 0), all lock: ss 3.15 V 2.4G (+1067 ppm) 0/892 (never seen locked in v5); ff 2.4G (−652) 0/892; tt 3.24G (−275) 0/1208; tt 2.4G (−22) 0/892.

Negative controls fail as required: UP/DN swap at +558 ppm (72/892), votes off at −2310 (17) and +3200 (25).

## Attribution

pt_cdr vote legs act correctly (forced steps, ss 3.50 V: proportional +5700 / −4410 ppm; integral a few ppm per vote). Limited pull-in is a property of the loop: the v5 ideal-VCO stand-in also fails from +3000/+5000. pt_cdr VCTRL creeps up +0.5..0.8 mV/µs with votes off or balanced (cause open: hold/OTA vs slow start-up node). That creep helps the slow side and makes the fast side diverge.

## Verdict

The gate as written (pull-in from −0.5..+0.5 % at ss 3.50 V) **FAILS on the fast side**. WRX-01 stays an erratum, narrowed (A+B ruling 2026-12-08): the window is about −5000..+3000 ppm, and the design FLL residual (±1000 ppm, `cdr_pi_model.py`) is inside it. **Bring-up rule changes: aim the FLL hand-over slow** (the v4 "aim fast" note is wrong beyond about +3000 ppm).

Files: `cl6.py`, `runq.py`, `summ6.py`, `wrx01-v6.json`, `vstart_cal6.json`, `settle_fit.json`, `runs/*/result.json`. Commits ccaa1177, e81d275b, 6c3e15da.
