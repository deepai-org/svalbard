# V9 ring model and bulk audit

Both chip manifests use pt_pll_ring for pll_cdr. The four stream comparisons cover the unfilled and private filled candidates. Across 26 populated geometry layers the cell has zero XOR area versus c5bf0dfa. The superseded cb629576 control differs on six layers including COMP and Poly2. The test checks cell geometry and the instance transform. It does not measure top-level coupling.

The published pll_ring.ext.spice (512031ac) still includes the stage-0 NMOS clamp. The standard K8 SPICE portion therefore counted one extra device per chip. The GDS tap checks use the actual candidate files. check_ring_bulk.py replays the SPICE scan with only that master replaced in memory. Fresh C-only extraction of the old GDS reproduces the published scan. The v9 extraction removes the XRING/N1 to VSS device gated by XRING/P1. Both 53-block scans remain clean with 43,835 MOS on RF and 21,991 on wired. An injected floating bulk in the new ring is detected on each chip.

Magic reports 3,640 missing-node capacitor warnings per GDS, all under dcf_taps. Node names and multiplicities match across versions although the endpoint order differs. Both outputs contain 4,610 capacitor records. Treat the C-only model as a simulation approximation. The CDR calibration bench aliases the filter node at the 20 µm resistor from ATB_VCTRL to its previous name so both sides receive the same initial voltage.

Run extract.sh from this directory on the shared host. Run check_ring_bulk.py with the programmable_transceiver_platform project directory as its argument. The original xor.sh runs in the rf813-ground-link/wired-review/cdr staging directory, with chip files and manifests mounted read-only.

## R+C comparison

After extract.sh provides both ring.gds files, run rcx.sh in a fresh directory with those old and new subdirectories. The script runs the same resistance extraction and C repair on each GDS. Run python3 check_rc.py with the project directory as its argument to compare the saved results against the published R+C view. The MOS comparison uses the four terminals after stripping resistance subdivisions, model, width, length and multiplicity. It does not establish resistor-by-resistor equivalence.

Both extractions have distributed resistance on 236 of 238 nets above the 2 fF cutoff. XFT.VPBF (190.5 fF) and a_22712_n10260 (5.0 fF) remain lumped in both. Repaired v9 ground C totals 5.614 pF with zero reported relative error and 2,299 coupling pairs restored. The archived R+C model and old control have identical MOS multisets. Only the clamp disappears in the new model. Both have the same 34 ordered pins as the archive. The CDR calibration uses the separate C-only extraction with the filter node alias described above.

## CDR startup discrepancy

The wired C6 TT bench at 27 °C, 2.95 V VREG and 1.1427 V precharge showed a model-dependent result. With the hierarchical Magic extraction (314b5bd0, internal filter node renamed for precharge) PH0 last crossed 1.475 V rising at 3.469 ns in 300 ns. CKP0 stopped as well. The old hierarchical control oscillated, as did the v9 flattened C-only extraction (5b3d7e23) with the original filter node name. There were 15 and 16 PH0 rising edges respectively from 20 to 45 ns. The flattened extraction avoids the missing-node capacitor warnings. The differing startup results leave actual startup margin unverified. The hierarchical view is used for device-count and bulk tests only.

Run calibrate.py in the staging directory for the hierarchical control. Run flat/calibrate.py for the flattened calibration. start_test.py accepts old or new and hier, conly or rc. It uses the same stimulus and shortens the transient to 45 ns. audit_start.py recomputes edges and swings for completed runs in staging, comparing against the original 300 ns hierarchical trace. start-summary.json is an interim record covering only the listed cases. The 20–45 ns interval spans the release of precharge at 25 ns and is unsuitable for frequency trim or a tracking claim.

The 45 ns v9 R+C replay at 1.1427 V precharge had no CKP0 rising edge. PH0 last crossed at 0.112 ns. From 20 to 45 ns it swung 4.72 mV. The test uses a 4 ps maximum step. See startup/new-rc/tb.cir and the compressed tran.txt, with time in column 1 and PH0 and CKP0 in columns 10 and 12. This is the wired CDR stimulus on a ring shared with RF. It does not demonstrate an RF startup failure.

Repeating the four C-only cases with a 2 ps maximum step preserved the v9 divergence. Swapping the two ground capacitances on VT and VH between extractions did not exchange the startup outcomes. The diagnostic substitutions are not candidate models.

The 12 ns probe/new trace adds the main NMOS gate taps for P0, N0 through P3, N3. Over 7–12 ns all four absolute pair differences remain below 1.18 mV. Pair common modes alternate around 0.35 and 1.98 V. In probe-early/new-add the approximate extra clamp produced up to 122 mV of pair imbalance but no CKP0 edge through 12 ns. The added device uses nearby taps without restored parasitics. This is a diagnostic substitution only.

In rc-sensitivity/reenable, forcing VENR low at 10.1 ns and high at 15.1 ns produced 13 PH0 and 13 CKP0 rises over 20–45 ns. The last CKP0 rise was at 43.60 ns. This establishes sensitivity to the enable waveform. Lock and host control of that waveform remain unverified.

The R+C single-enable failure reproduced with a 2 ps maximum step (refine/new-rc) and independently with the original v6 1.1370 V precharge at 4 ps (rc-sensitivity/v6-bias). Both show only 4.72 mV PH0 swing after 20 ns and zero CKP0 rising edges through 45 ns.

Both routed DEFs connect digital c_pll_cdr_en to pll_cdr.EN and core_bias.EN_pll_ring_rx. In rtl/pt_ctl_decode.sv the ring enable is gated by vreg_rx_ok and cdr_on. cdr_on also drives c_cdr_en. The re-enable diagnostic holds the CDR enable and ring bias current fixed. Repeating its pulse through software has not been demonstrated.

The fresh signed-v8 geometry extraction (3c54f696) aborted at 7.25268 ns with a timestep error at diode D4 in the 4 ps Gear run. The partial trace under aborted/old-rc cannot determine startup. The simulator returned rc=1 even though its enclosing Docker shell exited successfully. retry_solver.py uses the two hash-checked decks for matched 2 ps tests and requires a monotonic trace through 45 ns.

Both fresh v8 2 ps controls stopped early. Gear stopped at 7.27933 ns on switch SME0 and trapezoidal integration stopped at 7.26533 ns on D4. Their partial data in aborted/old-gear and aborted/old-trap are diagnostics only. retry_iterations.py sets the Gear transient iteration limit to 100 for both models while retaining the 2 ps ceiling.

For the v9 diagnostic pulse, check_restart.py verifies the decks against the original failed R+C stimulus and reconstructs threshold crossings from the compressed traces. The 2 ps and 4 ps runs each show 13 PH0 and 13 CKP0 rises after 20 ns. Maximum corresponding edge differences are 3.74 ps and 1.99 ps respectively. This is a short sensitivity test with ideal bias.

The 525 ns open-loop flat C-only control measured 60 PH0 rising edges in the 350–450 ns window at 1.1382 V precharge. The fitted frequency was 599.333 MHz versus the 600.180 MHz target, or −1412.02 ppm. The slope estimate of 2297 ppm/mV gives 1.1388 V for the next bench. Run `python3 flat/verify_trim.py` for the independent calculation. The control deliberately disabled voting and recorded 17 errors in 592 checked bits. The trim is an input estimate for a later test. It cannot clear the R+C startup or establish link operation.

The 45 ns 2 ps trapezoidal v9 control in solver/new-trap also has no CKP0 rise. PH0 swings 4.72 mV after 20 ns. Increasing the Gear iteration count on fresh v8 did not resolve the numerical abort at 7.27933 ns (aborted/iterations-old-gear). retry_sparse.py selects SPARSE instead of KLU for both models while holding the 2 ps Gear transient setup fixed.

The v9 Gear run with itl4=100 generated the same 45 ns trace byte for byte as refine/new-rc. The original trace and the copy under iterations/new-gear share SHA-256 c588a9e9 after compression. compare_sparse.py checks the matched SPARSE results in staging when both have completed.

Both fresh extractions reached 45 ns with SPARSE and a 2 ps Gear step. The only PH0 rise in either trace occurred before 0.114 ns. Neither produced a CKP0 rise. From 20 to 45 ns PH0 swung 4.719 mV with the v8 clamp and 4.722 mV without it. These matched controls show no startup benefit from restoring the clamp in this bench. The CDR remains unverified for use. The older archived R+C extraction is a separate control. Run `python3 replay_sparse.py` to check the compressed traces, ring hashes, identical bench inputs and reported clock measurements.

The archived R+C model 54eaa5c8 and the new model 788b33e8 were also
compared on the same 4 ps maximum-step, 45 ns bench. The archived run's
Docker client timed out after 5,400 seconds. The simulator continued and
wrote all 12,976 samples through 45 ns. The collector checked the container
image, input hashes, simulator completion and trace continuity. Run
`python3 replay_control.py` to recheck both compressed waveforms and
compare the decks. Neither trace has a CKP0 rise. PH0 swings over 20–45 ns
were 4.719 mV archived and 4.722 mV new. This control gives no evidence that
restoring the old ring would recover startup. CDR operation remains open.
