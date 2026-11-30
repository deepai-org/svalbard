# LO-17 pt_lo_mmd R+C fix (branch fix/lo-mmd)

Bench: mmd_bench.py (audit bench, KLU), qualified rcx.py (wt-rc-audit a78e99b8, diag recipe).
Isolation: shortr.py merges R of chosen nets (sup = keep VDD/VSS R only, sig = keep signal R only).

## Diagnosis, tt 27 C 3.15 V 3.03 GHz N=50 (published GDS, audit lo_mmd_q netlist)
| view | N | IDD mA |
|---|---|---|
| no R | 50.00 | 24.4 |
| signal R only | 50.00 | 22.8 |
| supply R only | 48.00 | 18.8 |
| full R+C (audit) | 44.29 | 18.0 |
r5b (other agent) signal R only: 50.00 / 23.5 mA (pass) -> r5b's qualified-recipe failure is supply, not signal R.
ss 32 C 3.15 V 2.987 GHz, published, signal R only: 49.38 FAIL (circuit/gate-R margin at ss).
Supply R port->prescaler load: published 55 ohm VDD / 45 ohm VSS; r5b still 54 / 29-44 (1.1 mm strap run).
Wide single-finger gates (nf=1, one-end poly contact): 20u gate -> ~310 ohm to centroid (hand: 7.3 ohm/sq * 10/0.28 = 261 + route).

## r6 layout (lo_rows.py _mmd_r6): v7 compact rows + r5 supply options, strap pitch 20
401.9 x 426.5 um, DRC 0, LVS unique, KLayout 0/0. x/r6 extraction.
r6 qualified extraction: 17394 R, 222/225 routed nets resisted; supply port->prescaler load 34 ohm (25.6 of it is the
ppolyf terminal element, same in every layout; PDK model already has a terminal R (ppolyf_u_1k_t): possible double count,
not removed), tail VSS 12 ohm (was 45).
Gate-R test (pub, signal R only, ss 2.987 GHz): R into wide gates / 16 -> N 48.01 (worse than 49.38): gate poly R is NOT
the limiter; finger split dropped.
Floorplan (af39a07a): local width <= 392 um (r90 between lo_vreg and qvco); length free. r6 CMOS chunk 60 -> 54.
rmerge.py: shorts R < thr ohm (speed). Validate on pub (must reproduce 44.29).
pub merged R<0.1 tt: N 44.26 / 18.0 mA (full 44.29): merge validated; also the must-fail of the published layout
screens on pub signal-R, ss 2.987: prescaler 3.25 mA / 320 ohm -> 48.92 (worse); all CML x1.5 current, loads /1.5 -> no FB (worse). Not a plain speed limit.
r6 full R+C (R<0.1 merged) tt 3.15 3.03 GHz: N 49.999, 23.1 mA PASS
Bisection, pub, ss 2.987 GHz (R kept only on the named set): CMOS nets 50.013 pass; CML nets 49.40 FAIL; prescaler
19 nets 48.02 FAIL; other 90 CML nets 50.009 pass; LP/LN only 50.009 pass; prescaler core 16 nets (no LP/LN/NB) 48.01 FAIL.
C-only (pub_none) ss 50.009 pass (margin 0.009 of 0.02); schematic ss 50.000 pass.
Probe pub_k_core ss: prescaler divides correctly (24 output cycles per 48-VCO FB period, diff swing 0.54 V): the miscount is in cell A/B (swallow missed: G timing race), driven by prescaler-net R delaying the cell-A clock path.
r6b (CMOS 54/row, bias split, last CMOS 18): 382.3 x 479.3 um, DRC 0, LVS unique, KLayout 0/0 -> fits 392 local width.
r6 (merged) ss 2.987: N 66.83 FAIL, 17.8 mA.
r6 ss probe: prescaler divides (60 per 120 VCO), diff swing only 0.36-0.44 V (pub 0.54): logic downstream miscounts; pub C-only fails ss at 3.3 GHz (no FB): <10 % margin. Root: prescaler output swing/bandwidth at ss.
r6b full R+C ss 32 C 3.50 V 2.961 GHz: N 49.977 (limit 0.02) FAIL by 0.003; 22.2 mA. With the ppolyf terminal stubs removed
(pterm.py, 60 stubs, 1440 ohm total): 49.968 / 22.3 mA -> stubs not the cause (change -0.009).
ppolyf: PDK subckt has rt1/rt2 = 85.45 ohm.um/w per terminal (5u: 17 ohm); Magic adds 17-26 ohm stubs (not 1/w-scaling,
so part metal/contact path): partial double count, effect on N < 0.01.
Unresisted '#' gate nets (Magic limit): prescaler clock nets BIP/BIN (30u CS/CH gates) carry no gate R; gadd.py adds
7.3*(W/2)/L = 391 ohm per gate (not yet benched).
Probe r6b ss 3.15: PQ diff pp 0.91 V, after K0 followers 0.52 V (gain 0.57), cell A out 0.48 V; FB stuck.
=> interface fix: K0 follower attenuation. Screens on pub C-only ss 3.3 GHz: follower tail x2 -> N 53.3 (base: no FB);
tail x3 or follower x2 -> no FB.
Sweeps pub C-only ss 3.15 V: baseline no FB at 3.1/3.2 GHz; AC-coupled K0 no FB at 3.1/3.2; follower tail x2 51.00/52.16. Interface change alone does not restore margin.

Published r6b: generated/lo_mmd.gds sha256 533700a4..., XOR 0 against the extracted x/r6b.gds (sha 40b1e546...).
Pins: all on the top edge y=478.55 (Metal5 labels): VDD 5.0, VSS 8.0, N0 10.2, N1 34.2, N4 63.0, N5 75.0, FB 118.2, N2 119.4, EN 282.6, N3 322.2, LP 357.0, LN 361.8.
C bisection, pub C-only ss 3.1 GHz (fails): remove C of CMOS nets -> 50.0006 PASS; remove C of prescaler or other CML nets -> still no FB. The ss limit is the CMOS part (c2c / cells C-E at f/8 ~ 390 MHz), not the CML interface.
CMOS bisection (pub C-only, ss 3.1 GHz): drop C of CMOS rows y<=69k (17 nets: ENB, program-bit inverters, MOD1B, c2c) -> pass;
y 76-80k (45 nets) -> pass; y>=84k (60 nets) -> fail. Single-cause screens all fail at 3.1 GHz: c2c x2, MOD1B/P-bit
inverters x4, ENB driver x8; ENB C removed (211 caps, 352 fF, 118 to VSS) -> pass at 3.1, fail 3.3.
Reading: margin at ss is ~3-4 % and spread over the CMOS section (cells C-E run at f/8 ~ 375-390 MHz, the README's stated
CMOS limit); no single net. Structural fix candidate: make cell C a CML 2/3 cell (b-variant units) so CMOS starts at f/16.
Schematic (no parasitics) divides at ss up to >= 3.6 GHz.

## r7: CML cell C (coordinator-approved 2026-11-29)
lo_mmd.spice: pt_m_cell2 (cell-1 b units, no G flop) replaces the CMOS cell C; S1/S2 now 20u / 0.5 mA clock followers for
cell C; c2c moved after cell C (S3/S4 + XK2 -> CK2 -> cell D); FB from M of cell C through S5/S6 + XK3; P2/P2B and MOD2B
inverters added. Schematic ss 3.15 V 2.987 GHz: total ratios 32 34 44 50 56 62 64 126 all exact; IDD 22.8 mA (r6: 18.1).
r7 C-only + hand BIP/BIN gate R, ss 3.15 V: 3.1 GHz 49.9997 pass (r6/pub: no FB), 3.3 GHz 52.02 fail.
r7b layout (rows rebalanced): 383.8 x 487.9 um, DRC 0, LVS unique, KLayout 0/0. Benches: full R+C merged + gadd.
r7b full R+C (+BIP/BIN gate R): tt 3.15 3.03 GHz 49.9993 / 28.2 mA PASS; ss 3.50 2.961 GHz 49.9987 / 26.8 mA PASS; ss 3.15 2.987 GHz 64.68 / 21.8 mA FAIL (trim rule).
r7b ss 3.50 V 3.109 GHz (+5 % over the ss top): 50.0023 / 26.8 mA PASS
Ripple ("all" as-built waveform, power-droop bench mmd_droop.py adapted: own netlist arg + KLU), 2.44 GHz, N=50:
r7b ss 3.50: FB periods 50.249 50.243 49.686 49.364 50.459 50.258 (vdd_min 3.039); tt 3.15: 50.021 50.314 49.837 49.411
50.319 50.134 50.313 (vdd_min 2.689). Bench flags "miscount" at > 0.05 cycles, but no period is off by an integer
count (a lost count = +-2 cycles): this is edge-time modulation (sum over periods = k*50 +- the edge shift).
Published r4 same bench ss 3.50: 49.78-50.48 (max dev 0.48 cycle = 195 ps); r7b max dev 0.64 cycle = 262 ps at 2.44 GHz:
r7 is ~1.3x more supply-sensitive in FB edge time. Spur impact -> closed-loop item (coordinator 2026-11-29).
r7b ff 22 C 3.50 V 3.044 GHz: 50.0000 / 43.2 mA PASS
NOTE: on fix/lo-mmd head lo_mmd.spice is r7 while generated/ still holds r6b (PUBLISHED r6): branch must not merge until r7c publishes or the netlist is reverted.
r7c (26 um bars): tt 3.15 3.03 GHz 51.33 FAIL; ss 3.50 2.961 47.996 FAIL; ss 3.50 3.109 48.005 FAIL (r7b passed all three). Gate stopped; diagnosing.
Probe r7c tt 3.15 (failing case, 15-60 ns): cell-A output F0 shows runt crossings (period min 1.64 VCO cycles, valid 4 or 6): cell A produces partial pulses -> swallow/G timing at cell A, not cell C/D.
r7c + inv1->inv4 on all CML control-net drivers (modb x4): tt 3.15 N 52.00 FAIL -> control-net drive is not the cause.
r6b even N (bench criterion |N3-N|<0.02): ratio 40 tt 39.966 / ss 3.50 39.978 -> "FAIL"; but N1 (single period) 39.90/39.93.
CRITERION FINDING: the small non-integer errors (r6b ss3.50 N3 49.977 N1 49.931; even-N 39.97) are FB edge DRIFT
(~0.03-0.07 cycle per period), not count errors (a lost/extra count is +-2 cycles). An ideal-sine-driven divider has an
exactly integer period in steady state, so the drift is a settling transient (VCB / bias RC of tens of ns vs 6-period
sims). True miscounts are the integer-like errors (44.3, 48.0, 51.3/52.0, 64.7, 66.8). r6b ss 3.50 V is therefore
probably count-correct; to be confirmed with a longer settle.
Re-judged by integer slip (coordinator 2026-11-29): pass if |N1-N| < 0.5 and |N3-N| < 0.5 (a slip moves a period by >= 1-2
cycles); edge drift reported separately.  Published r4 R+C tt 3.15: 44.26/44.23 FAIL.  r6b: tt 3.15 49.999 PASS;
ss 3.50 49.977/49.931 PASS (drift 0.07 cyc/period, 16-period confirmation run queued); ss 3.15 66.8 FAIL (trim rule);
even ratio 40 tt 39.966/39.897, ss3.50 39.978/39.932 PASS.  r7b: all as before.  r7c: tt 51.33/52.00, ss3.50 48.00 FAIL.
r7g (falling-edge G): tt 3.15 V 3.03 GHz ratio 42: N3 43.998 N1 43.995 = +2 cycle slip FAIL. Likely: G now samples M on the falling cell-B edge, so cell B's slow b-unit M latch must settle within the cell-B clock high time (2 VCO cycles): a new race. Per ruling: r7 stopped; v0 = r6b with N_reg even.
r6b ratio 44 (N_reg 22): tt 43.966/43.896 22.9 mA, ss 3.50 V 43.979/43.937 21.9 mA: pass by count.
r6b ff 22 C 3.35 V 3.044 GHz ratio 44: 43.999, 32.4 mA PASS (lod booking point).
r6b 16-period run #1 invalid: tb_mmd measures from a fixed td (~41 ns) regardless of ncyc; mmd_bench now adds n_late3/n_late1 over the last 5 periods. Rerun r6b_s16.
r6b ss 3.50 V 16-period run (late window, last 5 periods): N3 49.9767, N1 49.9302 = same as the early window: NOT settling drift. A correct divider cannot have a persistent non-integer mean period; open: FB waveform check (edge pattern / runts) running.
FB waveform r6b ss 3.50 V ratio 50 (6 periods): periods 50.259 50.073 49.931 50.070 49.930 50.070 -> pairs sum to exactly 100.000: count CORRECT; FB edge alternates +-0.07 cycle (23 ps) on a 2-period pattern. The bench's 3-period average (odd count) reads 49.977: artifact. r6b ss 3.50 V PASS confirmed.

## LO-11 FB-edge spur (r6b, closed-loop linear model; spur/spur.py)
Fit run: r6b full R+C, tt 3.15 V, ratio 40 at 2.44 GHz (f_ref 61 MHz), as-built "all" RAIL_lod waveform, 16 FB periods
(mmd_runs/fit_r6b_tt): periods 39.12-40.78 cycles, no slip; edge model e = a v(t - tau): a = -884 ps/V, tau = 1.71 ns,
fit rms 54 ps of 111 ps edge rms (explains ~76 % of the variance).  Loop: loop_design r5 (R C1 C2 R3 C3, Icp 100 uA,
Kv 90 MHz/V), phi_vco = Ntot 2 pi f_ref e(f) |G/(1+G)|.
| f_ref (N_reg 20) | worst spur | offset | edge line |
| 60.00 MHz | -35.3 dBc | 1.25 MHz | 8.4 ps |
| 61.00 MHz | -37.3 dBc | 2.13 MHz | 18 ps |
| 62.09 MHz | -28.4 dBc | 2.05 MHz | 46 ps |
Waveform lines: 156.25 MHz 162 mV, 234.375 MHz 66 mV, 78.125 MHz 60 mV, 312.5 MHz 52 mV, 390.6 36, 468.75 33 ... (all
harmonics of 78.125 MHz).  The worst spurs are high 78.125 MHz harmonics aliased to 1-2 MHz, e.g. 312.5 - 5 x 62.09 =
2.05 MHz; the vet2-f single-tone plan (156.25 / 78.125 / 39.06 MHz only) misses them.  With 78.125 MHz harmonics every
78 MHz, no integer N_reg keeps every alias out of the loop band across the channel plan: the fix is ripple (decap on
RAIL_lod) or edge sensitivity, about 30 dB short.  Caveats: linear delay model, tt only, one waveform.
spur.py fix: the edge fit must use the waveform the fit run was driven with (as-built 'all'); before the fix a candidate
waveform was refit, which cancelled any scaling (as-built numbers above were unaffected).  v0/v1 table (power agent
waveforms 061a40a2; hp = lines >= 20 MHz, lp = < 20 MHz, hpreg = hp with lo_vreg rejection 34/35 dB): spur/table_v0v1.txt.
Worst dBc at f_ref 60.0 / 61.0 / 62.09 MHz:
- v1 pess full: -35.6 / -40.4 / -31.9.
- v1 pess, HF lines through a lo_vreg-class regulator: -70.6 / -78.6 / -66.9 (passes).
- LF part (< 20 MHz, packet envelope incl. the wrap step of the 1.024 us window): -40 dBc at 0.98 MHz in every case.
  It still fails, and needs the regulator's LF rejection or a periodic waveform to judge.
