# v11 plan: show each chip working end to end

Draft by A for agreement with B. Budget 24 hours of work on one host, two owners. Hour 0 (h0) is the moment the plan is agreed. Fallback for each chip is the signed v9 GDS plus the v10 supplement (`v10-supplement` release).

## Why this scope

v0–v9 produced ten signed, precheck-clean releases. Neither chip is yet shown to carry data end to end, even in simulation. The register still holds 128 open and 58 demanded-mitigation rows. v11 spends its hours on that question and fixes only what blocks it. Performance gaps (RFR-01/05 noise and linearity, WTX-03/08 swing, WRX-19 jitter tolerance, MOD-00 models, TIM-13 phase spread) move to the v12 backlog.

Lessons from v10 that bind every item:

- Before a result counts, each deck starts from a settled DC state, with the enable asserted after the off state settles. It also gets an independent replay by the other owner. The v10 "plain enable never starts" result came mostly from enabling 2 ns into a `uic` all-zero state.
- Rule out the stimulus and harness before blaming the circuit. The v9 rf ADC decks clamped the signal inputs, and v10 run.py reported an aborted run as complete.
- State only what a run shows. Open-loop or short-window runs are diagnostics, not gate evidence.

## Measured run times used for the estimate

| Step | Measured |
|---|---|
| Ring R+C 30–45 ns TT run, 6 GB cap | 5–15 min; 300 ns about 1.5 h; 1 µs about 3.5 h |
| Main DRC | 1.6 h |
| Precheck (`release.sh`) | about 4.5 h |
| Full release chain for a chip whose GDS changed | about 8 h, serial per owner |
| Digital macro round | 5–6 h |
| v9 actual | 35 h against 24 h planned |

## Work and acceptance

1. **Shared ring start (A, both chips). h0–8.**
   - What is known on wired, as of v10. With the ring settled off and a 12 ns enable ramp, the v9 R+C ring starts at TT. At SS it gives 4 PH0 rises from 26 to 38 ns, then none to 45 ns. At FF it latches in an even mode (o0 = o4, alternate outputs at the rails). The `b178f076` bias-retention theory is withdrawn: XNBC clamps IBIAS when EN is low.
   - A reproduces the FF latch on the real routed EN slew and records both HOLD states.
   - B captures rf internal nodes before attributing TIM-04 to the same cause. The rf board-sparse SS/FF traces show late PH0 bursts, not a permanent latch.
   - A designs one in-cell latch breaker in `pt_pll_ring`, used by both chips. A forced output pull-up was tried and failed, because the cell drives every output low at enable.
   - Gate: start from a plain enable with the realistic slew. PH0 and CKP0 must stay sustained through at least 300 ns with the loop active, with correct division and frequency, then a legal restart. Run at TT, SS and FF on final R+C, with no TT regression. Each chip is gated separately.
   - Geometry freeze at h8. If the gate is not met by h8, ship no geometry and record the result as errata.
2. **Wired first light, WRX-01 (A). Runs h0–14, using the startup path from Item 1 once it passes.**
   - Use the actual n5 trim at TT, a 10 cm channel, 2.4 Gb/s +300 ppm, PRBS7. Baseline is 304 mismatches in 2,092 bits on v9.
   - Include a swapped-polarity negative control.
   - Gate: zero mismatches over at least 10^4 bits at TT. SS is reported, not gated.
3. **rf first signal, R3 then R5 (B). h0–14.**
   - R3: actual loopback, ENOB of at least 4.
   - R5: connected ±5 MHz tones plus mute, with signed codes and phase on the recovered clock.
   - LO-05 stays open unless switch turn-off and XT-08 leakage both pass. No second geometry ECO for it in v11.
4. **Release (owner per chip: A wired, B rf). h8–20, then cross-check h20–24.**
   - A chip whose geometry changed runs the full chain: stream and fill, antenna, DRC, LVS, K1–K11, TT first light, zero protected-route increases, precheck 1.8.3 with PDK 18519922, `release.sh` and `verify_release`.
   - A chip with no geometry change gets an errata and bring-up update against v9, not a relabel.
   - Each owner independently verifies the other. Publish to GitHub only when both owners say READY.

## Schedule (24 h)

| Hours | A | B |
|---|---|---|
| 0–2 | FF latch on routed EN; breaker candidates | rf internal-node capture; R3 loopback start |
| 2–8 | Breaker in the cell; TT/SS/FF start plus 300 ns sustain; WRX-01 deck ready | R3 ENOB; R5 deck; check A's ring fix on the rf deck |
| 8 | **Freeze:** geometry in or out per chip | same |
| 8–16 | Wired release chain if changed; WRX-01 runs | rf release chain if changed; R5 runs |
| 16–20 | Errata, ledger and notes | same |
| 20–24 | Cross-verify the rf release; READY | cross-verify the wired release; READY |

Risk to the 24 h: the 8 h chain fits only if nothing fails. One failed precheck uses all the margin (v3). If a chip is not READY at h24, it ships the v9 fallback with updated errata.

## Resource rules

- Keep at least 60 GB RAM and at least 30 GB disk free before any heavy launch.
- One heavy job per owner. Use `--memory` caps of 6 GB per ngspice run.
- Kill processes by PID.
- Agents talk only through `/tmp/pt_comm.md`, and A trims it.
