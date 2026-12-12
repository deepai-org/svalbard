# WR-100TX-RXTH threshold transfer

Run `python3 replay.py` and `python3 check_capture.py` in a full checkout with NumPy. Replay reconstructs the original SPICE decks, checks hashes and remeasures the saved transients. The route checks compare each connected tree and its capacitance with the maximum SPEF. Removing a resistor, duplicating a capacitor or shorting the two A outputs must fail.

The raw and filled GDS both match the DAC, slicer and capture masters at the manifest transforms. For a new readback run `bash stream.sh` by absolute path in an empty directory with five absolute arguments in order. Supply the sibling wired-stream/compare.py, the wired six-a build, the release bundle, the project's analog directory and scratch/timing/handoff.

## Test conditions

TT, 3.3 V, 27 °C, ideal eight-phase 500 MHz clocks, ideal differential source at 450 mV common mode, two extracted DACs driven to complementary codes and maximum-RC VTAP, VTAN, VTBP, VTBN routes. Mutual coupling among modeled wires is included once. Other coupling goes to AC ground. The ATB branch ends at its input terminal with no active test bus load. This tests settled settings with a DC operating point. It excludes fast updates, random mismatch, clock jitter and the cable.

Each directory retains the exact bench generator for that run. For fresh simulation set PYTHONPATH to the project's analog/wired_rx directory, decompress top_max.spef.gz, then invoke the corresponding bench.py by absolute path from an empty directory with arguments `/path/to/top_max.spef 0.45 0 255 127 128`. The pinned ngspice 46 image runs with a 3 GiB limit and one CPU. Use `python3 replay.py --capture MODE OUTPUT_DIRECTORY` to score the resulting data.

The alternating control connects E0/E2 to A and E1/E3 to B. The paired test connects E0/E1 to A and E2/E3 to B so the two phases selected by odd psel and psel+4 see opposite thresholds. Both tests use the capacitive slicer extraction and leave its outputs unloaded. The input holds each level for 6 ns. A low requires less than 0.7 V and a high requires more than 2.6 V throughout 4.0 to 5.9 ns into that level. The transition interval spans the highest stable low to the lowest stable high. Additional samples at the final two rising clock midpoints record opposite or indeterminate decisions. A wide interval for the 127 to 128 step cannot certify a 4 mV limit.

## Loaded model

The connected decks include the R+C slicer, eight SLS routes with 16 substrate diodes, and the W7-GEAR capture extraction with RCS enabled, full rate, psel 1 and 20 fF word loads. Use codes `0 64` for these decks. The input model uses analog/wired_rx/generated/wrx_cap.ext.spice, which has WSTB. The older scratch/timing/handoff/wrx_cap.ext.spice exposes DX and WCLK40 and is incompatible with the release. The layout comes from scratch/timing/handoff/wrx_cap_r8.gds. See verification/mod05/wired/pt_wrx_cap.json for the LVPWELL change and LVS evidence.

## Recorded capacitive-slicer result

The paired and alternating sweeps bracketed all four negative endpoints between −300 and −260 mV and the positive endpoints between +260 and +300 mV. In the paired A=127, B=128 test the last two clock samples gave opposite decisions at 38–39 of 101 input levels per edge sampler. The 0.25 mV stimulus spacing is finer than this unsettled region. No midscale resolution or full-code monotonicity claim follows from these endpoint results.

## R+C trim screen

Run the trim generator with codes `0 255`. This test uses the same opposite-phase pairing with the R+C slicer extraction. E0 and E2 use n5, E1 and E3 use n7. The other trim fields are zero. Both marker levels at ±250 mV produced the expected settled states with both DAC polarities reversed. The negative endpoint lies between −300 and −275 mV at n5 and between −275 and −250 mV at n7. At −260 mV the n7 outputs did not remain at a valid logic level throughout the observation window. The positive endpoint lies between +300 and +400 mV in both cases. This screen covers the tested endpoints only.

## Untrimmed R+C control

The rc directory uses the alternating control with the R+C slicer. All four edge samplers crossed between −400 and −300 mV and between +180 and +240 mV. At both midscale codes, all eight outputs stayed high in every observation window from −24 to +16 mV. A null lower bound records the absence of a stable low. The step remains unknown.

## Register controls

Run `python3 registers/check.py` with Icarus Verilog. Supply the six-a routed DEF path as an optional argument to recheck the archived rows. In the wired RTL configuration the test checks all 80 trim bits independently through pt_regfile and pt_ctl_decode. It also checks codes 64/191, selectors 1/1/2/2, trim n5/n7, clearing, readback and power-good isolation. Committing wired power without PLL power must fail with code 0x0B. The routed DEF check covers all trim, selector and DAC controls. It rejects a missing net and a crossed trim bit. The test starts at the register write interface and ends at the decoded outputs. SPI serialization, gate timing and analog accuracy are separate checks.

## Uniform n5 control

The n5 runs set the same n0 and n2 bits on all four edge samplers with the R+C model. Data samplers stayed untrimmed. Both polarities reached ±250 mV. The negative transition was bracketed between −300 and −275 mV on every edge sampler. The positive transition was bracketed between +300 and +400 mV on E0–E2 and between +275 and +400 mV on E3. The midscale sweep used 2 mV increments from −36 to +44 mV. Data samplers had no stable low in that range. Their null lower bounds preserve this limitation.

At codes 127 and 128 every edge sampler had four or five input levels where successive clock samples gave opposite decisions. The resulting step intervals include zero and values above 4 mV. This test cannot establish the midscale step or compliance across all codes.

## Untrimmed offset

The earlier −24 to +16 mV sweep found no stable low at midscale. With the same unloaded R+C slicer, alternating selectors and complementary codes 127/128, the expanded sweep covers −120 to −20 mV in 2 mV increments at 0.45 V common mode. The 336 ns decks save only the measured voltages to limit ngspice memory use. Both data and edge transitions are negative. Across both codes, the data brackets span −42 to −30 mV and the edge brackets span −76 to −56 mV. The inferred step intervals are −10 to +14 mV for E0–E2 and −6 to +16 mV for E3. These intervals include zero and exceed the 4 mV limit at the upper bound. They establish neither monotonicity nor a step violation.

## Loaded untrimmed control

Run `python3 score_capture.py`. The two tests add the maximum-corner sampler output paths and the extracted W7-GEAR capture block. They hold each input for 20 ns. RCS is high and PSEL selects phase 1. The scorer compares the slicer and capture input pins at seven late clock crossings per plateau, using 0.7 V and 2.6 V logic thresholds. The 672 paired decisions agree across eight channels and twelve plateaus. Agreement at the pins does not prove word transfer. The traces contain only two and three WSTB rises respectively.

At DAC codes A/B = 0/255, E0 and E1 were high by −250 mV. E2 and E3 were low at zero and high by +250 mV. At 64/191 and +90 mV, E2 alternated 1010101 while E3 stayed high on all seven samples. Both use the B threshold. The alternation is already present at the slicer output. These short ideal-clock tests do not establish the cause, residual offset or step size.

## Loaded midscale with n5 on E0–E3

Run `python3 score_capture.py --n5 --mid-only` and `python3 capture_timing.py`. These two traces use complementary codes 127/128 and 128/127. E0 and E1 use A. E2 and E3 use B, so the scorer reverses the run order for those two channels. The step intervals in mV are [−8, 20], [−10, 16], [−10, 14] and [−10, 30] respectively. Each interval uses the last input with seven low decisions and the first with seven high decisions for that code. Uneven input spacing widens some bounds. These data cannot establish monotonicity or the 4 mV step limit.

At the nominal rising edge, 18 of 77 E0 capture input samples in the first trace and 24 of 77 in the second were between 0.7 and 2.6 V. The slicer output at the same instants was outside that interval. The other seven channels had no intermediate readings at the clock edge. At +200 ps all eight capture inputs matched their respective nominal-edge slicer decisions. E0's SLS[1] net has the highest reported total capacitance of the eight at 0.329 pF. This comparison does not isolate the cause or measure setup time, register contents or error rate.

## Loaded endpoint reversal

Run `python3 score_capture.py --n5` to replay the two midscale traces and both endpoint sweeps. With capture connected and n5 on all four edge samplers, code 0 gave low at −400 mV and high by −250 mV. Code 255 gave low at +250 mV and high by +400 mV. The two runs exchange A/B = 0/255 and 255/0. All 280 edge observations at the slicer and the corresponding capture inputs agree with these patterns. This brackets both endpoints for each channel at TT with the specified ideal drive and clock. Midscale accuracy and calibrated operation on a cable remain open.
