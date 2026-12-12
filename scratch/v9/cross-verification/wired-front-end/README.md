# Wired receiver routing sensitivity

The model uses the v9 six-route DEF `c26a9a5c` from the wired boot-path extraction. The min and max SPEF hashes in `route-evidence.json` also appear in `../wired-bootpath-full.json`. The test replaces both lumped 20 fF HSRX loads in the v6 first-light bench with resistor chains and node capacitances. Pair coupling appears once per element. Other coupled nets are held at AC ground. The resistance sums come from OpenRCX and differ from the layout sheet-resistance estimates used for route regression. Compare the two extraction corners separately.

Run `python3 check_fe_routes.py /path/to/top_{min,max}.spef` in Bash to check both paths. Controls remove a resistor, cross a receiver endpoint and duplicate a coupling element. Each must fail on both corners.

Run `python3 route_fe.py /path/to/scratch/v6/firstlight-wired /path/to/top_max.spef NEW_OUTPUT FE_tt` in the original bench environment. Repeat with the minimum RC file and a new output directory. Use `FE_ctleoff_tt` for the open-bias control. The script uses the guarded ngspice 46 image, one CPU and a 6 GiB memory cap. The v6 bench imports paths from the v5 release checkout.

The stimulus is the archived 10 cm channel waveform from the v6 bench. This isolates the path from the pad through the CTLE to the sampler input. It does not validate the v9 TX, recovered clock, slicer or full link.

For the maximum RC route with the archived waveform at TT, 39 of 64 ideal sample phases matched all 381 symbols of a cyclic PRBS7. The best sampled differential margin was 257.00 mV peak-to-peak at phase index 0. The phase origin is arbitrary. The calculation compares every rotation of a nonzero PRBS7 to three full periods. An all-zero vector and a single-bit error at the best phase serve as controls. The original TX capture had two errors outside the selected segment.

Run `python3 check_eye.py max-FE_tt` here and compare with max-FE_tt/eye.json. The archived sampler inputs were checked against interpolation from the seven-column raw transient to 1e-10 V absolute tolerance. archive_eye.py records that staging step and requires the original workspace.

The original v9 TX replay from_tx.py failed the edge-based preparation before the FE simulation. See ../wired-tx/nominal/prep-failure.json. A separate diagnostic word_source.py uses the ideal transmitter word grid, selecting one global sampling phase over 400 bits and replaying the first 381 contiguous analog symbols through the channel. It removes word-to-word timing wander. The source has a 36.36 mV differential seam. word_loop.py and word_loop.sh are specific to this diagnostic and the flat capacitance-only ring. A diagnostic success cannot clear the original eye or startup failures.

The minimum RC route with the same archived TT stimulus gave 38 of 64 phases and 460.49 mVppd at phase 53. Run `python3 compare_fe.py` to reproduce shared-eye.json. Both routes decode the same 381 bits across 27 common phase samples from index 44 through 6, wrapping at 64. Phase 62 maximizes the smaller of the two margins at 254.88 mVppd. The check accounts for the one-symbol shift across the wrap. This is an ideal sampler measurement on a repeated source. The v9 transmitter and clock recovery need separate tests.

The receiver bench retimes the archived 423.0882 ps symbols to 416.5417 ps. It also retimes the diagnostic word-grid symbols from 417.7935 ps to 416.5417 ps. The ideal sampler results therefore cannot establish asynchronous timing margin. validate_front.py checks both archived captures against raw transient interpolation and independently counts PRBS recurrence errors. It rejects the initial CTLE-off control at 36.48755 ns of 349.14526 ns due to a solver abort on diode D5. Ignore the eye values emitted for that partial transient. retry_off.py preserves its operating point and changes the transient solver to SPARSE.

## Receiver diagnostic using the v9 TX capture

At 10 cm and maximum route RC, all 64 phases missed at least two of the 381 symbols at zero differential threshold. At phase 3, errors at indices 11 and 19 repeated across both waveform periods. The 12 reported recurrence violations count parity failures over the doubled bit vector, a different measurement. The repeated source and the resampling described above limit interpretation.

A phase and threshold search found 10.525 mV of separation at phase 3. The first period's midpoint of +14.200 mV left 2.474 mV minimum signed margin in the second period. This is an ideal postprocessing result with the same repeated pattern. No physical slicer calibration or usable link has been demonstrated. The three loop decks keep zero threshold control. Their 16-point per symbol source interpolation still gives at least two errors when scored at zero on the 64-phase grid. Both normal inputs match and the swapped deck reverses the differential signal.

Run `python3 threshold.py`, `python3 repeat_word.py` and `python3 check_loop_drive.py` from this directory. Compare stdout with threshold.json, repeat-word.json and loop-drive.json respectively. The first test optimizes a separate threshold at each phase. The last test applies a single threshold. The compressed receiver trace requires zstd.

Run `python3 check_off.py` to replay the completed SPARSE control. It
checks the original deck hash after undoing the solver change and verifies
the sampled values against 259,679 points through 349.145 ns. With CTLE
bias open through 1 GΩ, none of 64 phases reproduced all 381 symbols.
The best rotation still missed one bit. The recurrence test has six
violations at its best phase, a different metric from the bit count.
The enabled max RC run had 39 exact phases. The off run uses a different
solver because the original aborted, so the comparison does not isolate
the effect of bias alone.

## Closed-loop replay with the v9 word-grid source

Run `python3 score_loop.py FL_tt NEG_swap_tt FL_tt_slrc`. The archive retains
crossing times, sampled voltages, interpolated controls and hashes of
the full transients. The TT loop uses behavioural samplers, the flat
capacitance-only ring with calibrated trim, and R+C CDR. Retiming the
repeated 381-symbol source removes TX word wander. It introduces a
periodic seam. The replay cannot establish asynchronous BER or startup.

The nominal run failed its zero-error gate despite +77.95 ppm final
frequency error and 0.304 UI peak-to-peak phase span. Of 2,092 checked
bits, 15 differed from the closest PRBS7 rotation. All 15 were at
indices 41 and 49 modulo 127 relative to the first checked bit. Linear
interpolation gave the same mismatch count. The original bench counts
45 recurrence violations, which are not independent bit errors. Swapping
the inputs yielded 2,044 recurrence violations and at least 1,016 bit
mismatches over all rotations. The v6 first-light pass used a different
source and does not establish a v9 pass.

The untrimmed R+C slicer run FL_tt_slrc also failed. It used the same
TX source, HSRX waveform, C-only ring and R+C CDR. All 80 trim inputs
were zero. The sampler model hash matches the published slicer.rc.spice.
The frequency error before voting was +86.51 ppm and ended at +1,875.54
ppm. The phase span was 0.998 UI. The best PRBS7 rotation missed 609
of 2,096 bits with either direct or interpolated sampling. The original
bench counted 407 recurrence violations. Both counts come from the same
1.549 µs run. The diagnostic does not establish a silicon error rate.

The uniform n5 repeat (FL_tt_slrc_n5) changed only bits 0 and 2 of
the negative trim bank on all eight samplers. The replay reconstructs
the deck from FL_tt_slrc and checks its hash and all 80 trim inputs.
The best rotation missed 304 of 2,092 bits with both sampling methods.
The bench counted 300 recurrence violations. Frequency error rose from
+92.68 ppm before voting to +1,319.79 ppm and phase spanned 0.992 UI.
The endpoint recovery seen in the threshold test did not restore tracking.
Run `python3 score_loop.py` to check all four captures.
