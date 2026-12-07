# HL-06 pt_core v5 re-harden (run FREEZE1, base 23d011ed)

## rf: FAILS gate. Ships the v4 macro (GDS 7a6ff91a), per the coordinator ruling of 2026-12-07

Gate: the HL-06 host-link domains need >= +0.150 ns setup at ss/3.50 V trim, and no domain may be worse than v4 at tt/ss3.15/ss3.50/ff.
Source: sta-report.json (OpenSTA, nominal slack, ns). The v4 numbers come from the digital_hardening-rf-v2 run. Each cell reads v4>v5.
Corners, left to right: tt_nom, ss32 3.15 V, ss32 trim 3.50 V, ss32 3.50 V, ff32, ff22, ffn40 3.60 V.

```
dom tt_nom_rate1 ss32_window_max_rate1 ss32_trim3v50_max_rate1 ss32_3v50_max_rate1 ff32_window_min_rate1 ff22_window_min_rate1 ffn40_3v60_min_rate1
hddr +0.861>+0.952 -1.726>-1.219 -0.617>-0.124 -0.617>-0.124 +1.358>+1.391 +1.390>+1.421 +1.759>+1.799
hsdr +3.847>+3.933 +2.346>+2.508 +2.856>+2.992 +2.856>+2.992 +4.341>+4.395 +4.376>+4.428 +4.875>+4.918
h2d +1.318>+1.244 -1.715>-1.689 -0.618>-0.567 -0.618>-0.567 +1.656>+1.615 +1.684>+1.643 +2.013>+1.982
h2d_cap +1.445>+1.446 +0.587>+0.591 +0.898>+0.903 +0.898>+0.903 +1.755>+1.755 +1.780>+1.780 +2.097>+2.098
d2h_oddr +1.388>+1.547 +0.354>+0.619 +0.690>+0.925 +0.690>+0.925 +1.810>+1.914 +1.839>+1.942 +2.164>+2.252
fc_half2   -  >  -     -  >  -     -  >  -     -  >  -     -  >  -     -  >  -     -  >  -  
h2d_pin +2.107>+2.473 -0.515>+0.123 +0.404>+0.960 +0.404>+0.960 +3.077>+3.318 +3.141>+3.377 +3.898>+4.087
d2h_fwd   -  >  -     -  >  -     -  >  -     -  >  -     -  >  -     -  >  -     -  >  -  
hword +2.134>+2.961 -0.441>+0.897 +0.431>+1.607 +0.431>+1.607 +3.236>+3.734 +3.289>+3.782 +3.928>+4.374
hcore +2.757>+3.447 -4.538>-3.141 -1.999>-0.819 -1.999>-0.819 +5.503>+5.903 +5.648>+6.052 +7.103>+7.504
```

- Fails at ss3.50: hddr -0.124 and h2d -0.567; the h2d->h2d_cap crossing is +0.093.
- h2d regresses against v4 at tt (+1.318 to +1.244) and at ff (about -0.04 ns).
- fc_half2 and d2h_fwd are not reported as setup clocks.
- The rg1c copies are bounded by the `*.rg1*` SDC crossing: PT_XING hcore->h2d to rg1c[2].c1 is +2.45 ns.
- Min hold across all clocks is +0.30 ns (ffn40), so there are 0 hold violations.
- The rf Magic export GDS was truncated (14.7 MB, EOF at record 891791), so rf parity, DRC, LVS and GLS were not run. GLS was stopped by the ruling.

## wired: FAILS gate. v4 macro (GDS 77f10d5f) remains

Same format as the rf table. The v4 numbers come from the digital_hardening-wired-v2r4 run.

```
dom tt_nom_rate1 ss32_window_max_rate1 ss32_trim3v50_max_rate1 ss32_3v50_max_rate1 ff32_window_min_rate1 ff22_window_min_rate1 ffn40_3v60_min_rate1
hddr +0.511>+1.164 -1.469>-1.026 -0.384>-0.027 -0.384>-0.027 +1.119>+1.562 +1.155>+1.591 +1.550>+1.926
hsdr +3.975>+4.057 +2.582>+2.727 +3.056>+3.181 +3.056>+3.181 +4.422>+4.477 +4.455>+4.509 +4.942>+4.987
h2d +1.244>+0.952 -1.845>-2.246 -0.705>-1.128 -0.705>-1.128 +1.616>+1.417 +1.644>+1.449 +1.984>+1.824
h2d_cap +1.457>+1.454 +0.609>+0.606 +0.917>+0.916 +0.917>+0.916 +1.762>+1.761 +1.787>+1.786 +2.103>+2.102
d2h_oddr +0.994>+1.426 -0.195>+0.454 +0.186>+0.791 +0.186>+0.791 +1.556>+1.832 +1.590>+1.860 +1.947>+2.188
fc_half2   -  >  -     -  >  -     -  >  -     -  >  -     -  >  -     -  >  -     -  >  -  
h2d_pin +1.998>+2.258 -0.705>-0.280 +0.238>+0.613 +0.238>+0.613 +2.989>+3.178 +3.055>+3.240 +3.841>+3.973
d2h_fwd   -  >  -     -  >  -     -  >  -     -  >  -     -  >  -     -  >  -     -  >  -  
hword +2.907>+2.757 +0.819>+0.546 +1.546>+1.298 +1.546>+1.298 +3.679>+3.604 +3.729>+3.653 +4.334>+4.299
hcore +3.181>+3.294 -3.064>-3.470 -0.834>-1.089 -0.834>-1.089 +5.743>+5.744 +5.883>+5.890 +7.334>+7.379
```

- Fails at ss3.50: h2d -1.128 (v4 -0.705) and hddr -0.027.
- Crossings at ss3.50: h2d->h2d_cap -0.228 and h2d_cap->h2d -0.089.
- Worse than v4 at every corner: h2d (-0.20 to -0.42 ns) and hword (-0.04 to -0.27 ns). hcore is worse at ss.
- Better than v4: hddr, d2h_oddr, h2d_pin.
- The rg1c copies are bounded: PT_XING hcore->h2d to rg1c[0].c0 is +2.03 ns.
- Min hold across all clocks is +0.23 ns (ffn40), so there are 0 hold violations.
- Export: Magic GDS, XOR 0, KLayout main DRC 0, antenna 0.
- macro_parity: outline_ok is true. pins_ok is false: 338 of 968 pins differ.
  - In every case the pin label's merged Metal3 polygon (the router stub joined to the pin) has a different length.
  - Pin x0/y and width match, and the LEF pin geometry is identical to v4.
- macro_parity: obs_near_supply_ok is false. M4 has 1697 added and 1489 removed polygons within 5 um of supply, so M4/M5 near-supply flags are present.
