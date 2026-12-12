# Wired v9 TX first-light inputs

This routed TT simulation completed and failed the far-end eye limits. The phase pass uses a real extracted ring and the stream macro to measure the word period. The full pass uses that period, the extracted wired TX, the a16 R-aware pad, a 2 nH bond and the distributed TX_MAIN and TX_POST routes from the six-route DEF. Non-TX aggressors are grounded for AC. TERM_VCM remains ideal. The operating point follows A_tt25_c255_l2 with MAIN 255 and POST disabled. These results cannot qualify POST operation.

In a fresh work directory with a net subdirectory, run extract.sh and ports.py, then run net/check16.py. The guarded Magic extraction uses the shipped d5005e37 GDS. The reference header is checked against the drawn block before reordering the 124 extracted pins. The new R+C hash starts with a148bb60. The old 7807b12b extraction is unavailable. Against scratch/v4/wtx08/net/check16.json the new extraction has 16,149 resistors versus 16,145. The remaining summary fields match, including 1,125 resisted nets, 5,375 X devices, 69 diodes, 44,911 capacitors, 30.33 pF total and 18.252 pF to ground. Electrical equivalence of the two extracted networks is unproven.

The scripts use the shared host paths in inputs.json. From the original run directory, ../../killers/k4/wired/bootpath/spef holds the v9 OpenRCX files. Run run_limited.py max with one BLAS and OpenMP thread under a 16 GiB address-space limit. Check the phase and data waveforms for complete simulation intervals before using any output. The script preserves separate output directories and refuses to overwrite them.

ngspice 47 inp_savecurrents in src/frontend/inp.c checks for the presence of the savecurrents keyword. Even setting it to zero requested global device currents. The original data pass exceeded the 16 GiB address-space cap at time zero, with a 25.087 GB estimate and a malloc failure. The harness returned zero with no waveform. run_limited.py fails on missing, malformed or truncated output and removes that one option from the data deck. The requested save and wrdata vectors remain identical.

The live retry used retry_after_savecurrents.py (original filename retry.py) with failed-current-save/tx-max as the first run directory. It verified the phase endpoint at 144.043 ns before reuse and required byte-identical regenerated decks and device models before editing the data option. data-retry.json records both deck hashes and the phase waveform hash. It does not certify completion of the data pass.

## Maximum RC result

At TT with the maximum SPEF, the gate eye was 2.1024 V by 0.781 UI, the pad eye 0.1235 V by 0.375 UI and the far eye 0.0485 V by 0.219 UI. The far-end limits are 0.200 V and 0.45 UI. The best phase decoded 400 bits without errors at 2.3935 Gb/s. The eye test fails. See nominal/data.sp for the 66 distributed route resistors and remote XPAD endpoints. The inherited route field in v9tt.json describes the internal ring connection. The top-level TX nets use inputs.json.

From this directory run `python3 check_far.py nominal` and `python3 check_prep.py nominal`. The former independently recovers the phase-pass clock and searches both polarities of all 127 PRBS7 rotations. It rejects a single corrupted centre bit in the error-free case. The latter reproduces the original v6 edge-counting preparation up to the failed segment selection. The first recurrence error is at index 133, leaving only 125 eligible symbols before the guard interval. Eight successive crossing intervals round to zero UI. This edge-derived grid differs from the known transmitter word clock. The 38 recurrence mismatches across the full trace are not a bit error rate.

| Differential leg | DEF sheet model (Ω) | SPEF minimum (Ω) | SPEF maximum (Ω) |
|---|---:|---:|---:|
| MAIN_P | 147.4 | 430.3 | 803.6 |
| MAIN_N | 144.2 | 399.0 | 797.7 |
| POST_P | 106.7 | 287.7 | 562.6 |
| POST_N | 112.2 | 304.8 | 600.4 |

The layout regression uses the DEF sheet model. The eye measurement uses the maximum SPEF. These estimates differ substantially. sensitivity.py min uses the minimum SPEF. sensitivity.py width scales each maximum SPEF resistance network to the DEF estimate while keeping maximum SPEF capacitances. This hybrid is a sensitivity control. Neither the layout estimate nor a hybrid result supersedes the measured maximum SPEF failure.

## Route model sensitivity

At the same TT operating point and the same source phase waveform, the minimum RC SPEF case gave 0.3358 V and 0.641 UI at the far end. Scaling the four TX resistance networks to the DEF sheet estimates while retaining maximum corner capacitances gave 0.5443 V and 0.766 UI. Both met the sampled eye screen with zero errors in 400 bits. In the separate edge-derived preparation both have their first recurrence error at bit 551, allowing the required 381-symbol source segment.

These controls show sensitivity to route modeling. The nominal maximum RC SPEF result of 0.0485 V and 0.219 UI remains a failure. The scaled resistances have no process-corner calibration. Run `python3 check_far.py min` and `python3 check_prep.py min`, then repeat with `width`. The original deck and wave bindings are recorded in each folder. The independent SPEF and sheet comparisons are in width-audit.
