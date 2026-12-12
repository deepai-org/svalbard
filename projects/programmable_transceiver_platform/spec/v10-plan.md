# v10 plan for first silicon

Scope agreed by coordinators A and B on 2026-12-12 (a336a13c). Budget ~24 elapsed hours on one host, two owners. Start at authorization. Baseline and fallback per chip are the signed v9 bundles, wired 67dd90ed and RF 93f0647b. See [the backlog](v10-backlog.md) and [bring-up tests](bring-up.md).

## Decision

Prioritize a repeatable start and observable data on both chips. Wired clock recovery and the RF external-LO converter clock via host_follow use the same CDR ring. Initial host training can use the TX ring independently. Both v8 and v9 failed the extracted wired startup diagnostic. RF startup has to be tested separately. A hard-driven enable pulse started the wired ring in simulation, but it bypassed the real controls. A firmware solution that works on v9 would immediately benefit both existing designs.

The RF receiver returned the same four ADC values on I and Q even with ideal LO. That trace is too short to locate a failure. The external LO also missed the switch off limit on every measured cycle. Test a known signal through the converter, then the mixer, before changing the LO driver. TX already has a diagnostic operating point 2.14 dB below target. Closing the full TX mask and power gap is less likely to enable first contact.

## Work and acceptance

1. **Shared startup first.** A owns the wired deck and shared ring, B owns the RF deck and independently checks the SPI sequence. Replay the failing C6 precharge and a cold supply ramp. Trace register writes through pt_ctl_decode and pt_vreg_seq to the extracted enable, bias and VREG loads. The regulated path already waits at least 50 µs. Use the independent r3 regulators in bring-up §7. The 100 µs unloaded wait belongs to r1/r2. Test the regulated payload path with REF_CLK present and the expected TX load. Keep reset bypass as a bench control only (PDN-11). Test a legal disable and re-enable using cdr.state and ring_c.config.line_pll. Both requests must be clear to drop enable. An ideal 10.1–15 ns low pulse is a diagnostic only. If existing controls fail, choose one bounded fix jointly. Consider an enable change or a CDR-only startup device only with evidence that it removes the latch. Restoring v8 alone already failed.

   Require sustained PH0 and CKP0 edges through the settled observation window, correct division and frequency for the chosen mode, then a successful restart. Test both chips at tt, ss and ff on final R+C with realistic rail and bias behavior, including the original failure stimulus. Archive edge counts, frequency, waveforms, commands, solver settings and hashes. A stuck enable or stopped clock must fail the checker. A proven sequence needs a replayable SPI script, timing limits and recovery instructions. Require clean block DRC/LVS for changes. If evidence is incomplete keep startup open and the affected chip at v9.

2. **Wired phase spread.** A may try one matched stage-load layout if Item 1 is on track. Require TIM-13 within ±20 ps at tt on shipped R+C versus 36.8 ps on v9. Report ss and ff. Reject a startup regression. Otherwise retain the v9 core and erratum.

3. **RF first signal.** B uses the R3 direct converter path or an equivalent injected baseband control to isolate conversion faults, then R5 with a known offset tone. Compare ideal quadrature and the real external LO path with width-aware loads. Include a muted input and a reversed offset. Record input, clocks, gain, sample rate, BB I/Q and signed ADC codes after settling over multiple tone periods. Require the programmed beat frequency, correct reversal, I/Q 90° ±10° before trim and a distinguishable tone above the muted control. Verify the selected clock path from RTL. An ideal ADC clock is diagnostic only. Claim R3 only for the actual loopback with ≥4 ENOB. Score all eight switch paths against the 0.50 V off limit separately. Test a bounded drive or bias adjustment within board limits if the connected LO degrades recovery. Retain the off-limit erratum unless all paths pass and leakage is checked. If recovery fails, report the first failing boundary with a reproducible trace.

4. **Wired recovery.** A repeats WRX-01 using the actual startup path and n5 trim at tt, 10 cm, 2.4 Gb/s +300 ppm. Compare with 304 mismatches in 2,092 bits on v9. Require zero direct PRBS7 mismatches across at least 2,092 bits, no recurrence violations, final error below 300 ppm in magnitude, phase span below 0.35 UI and the existing hold gate. Swapped inputs must fail. Keep W5 long-run BER separate. Record misses as errata.

5. **Release tooling.** A checks the hand-ECO route.log fixture, injected fault and consistent DRT baseline. B maps the 8 wired and 11 RF raw LVS findings to fixes or explicit exceptions. Defer remaining cleanup with ownership. Any new unexplained connectivity failure blocks promotion.

6. **Release decision.** A owns wired and B owns RF. Each independently verifies the other against signed v9. For changed silicon require Item 1, final stream and fill, antenna, DRC, LVS, K1–K11, TT first light, zero protected-route increases, precheck 1.8.3 with PDK 18519922, release.sh and verify_release. Bind reports, errata and ledger to the release hashes. Require both owners READY before promotion. Keep v9 for any incomplete chip. If only software changes, ship tested instructions and evidence against v9 without relabeling identical GDS. Record all unmet performance gates as errata.

## Measured run times this plan is budgeted on

From [BUILD-TIMES](../BUILD-TIMES.md) and the v8/v9 logs. Coordinator-A added this table so the hour limits below are checked against what each step has actually cost.

| Step | Measured | Source |
|---|---|---|
| v9 overall | planned 24 h, took ~35 h (plan `e04fbe78` 12-10 19:17 → GitHub release 12-12 06:28) | git log |
| Chip build (preroute, route, stream) | 36–45 min; a failed candidate costs 2.5–3 h | BUILD-TIMES |
| Stream + LVS + supply checks | ~20 min | v9 wired, BUILD-TIMES |
| Main DRC on the 1.8.3 deck | 1.6 h | v9 wired `chip_main` |
| `signoff.sh --all` | ~1.5 h | v9 wired |
| `release.sh` (smoke, fill, precheck 1.8.3) | ~4.5 h (KLayout DRC 2 h 31 m, antenna 1 h 23 m) | `pt_wired/v9/summary.txt` |
| **Full release chain for a chip whose GDS changed** | **~8 h, serial on one owner** | sum of the above |
| Digital macro round (PnR, STA, GLS, DRC/LVS) | 5–6 h | BUILD-TIMES |
| Ring R+C transient, 45 ns, one corner | 2–2.5 h | v9 old-ring controls |
| Routed enable deck (full path) | still running after 8 h | B, 06:30 |
| Ring layout iteration (TIM-13) | ~15 h for one partial fix (64.6 → 36.8 ps) | `d7bc2417` → `ca1670b8` |

What this means for the limits:

- Geometry freeze at hour 8 leaves 12 h for the ~8 h chain plus verification only if nothing fails. One failed release run (~4 h, as in v3) uses the whole margin.
- A digital (`pt_ctl_decode` / `pt_vreg_seq`) RTL change costs a 5–6 h macro round before the chip chain. It can only meet the hour 8 freeze if it starts by hour 2.
- Item 1 corners: with R+C ring runs at 2–2.5 h and the full enable path above 8 h, each owner fits about three ring-level runs by hour 8. Run tt and ss ring-level first; ff and the full-path enable deck finish during hours 8–20 and still gate promotion. A full-path deck that has not finished by hour 20 leaves the chip at v9.
- The ring layout change in Item 2 took ~15 h for one partial iteration in v9. It fits only if the change is drawn by hour 4; otherwise Item 2 goes to v11.
- Item 4 (WRX-01) uses multi-hour n5 closed-loop runs and needs Item 1's startup path first. Treat it as a stretch goal: start it only once Item 1 has a passing tt result.

## Time limits and handoff

- Hours 0–2. Inventory disk and measured run times. [BUILD-TIMES](../BUILD-TIMES.md) recommends 80–100 GB free for parallel builds, currently ~21 GB. Preserve releases and evidence. Reclaim disposable trials or serialize. One heavy job per owner. Reuse the two running wired enable diagnostics. They took over eight hours already. Start slow corner runs early. Agree the failure hypothesis and feasible release path.
- Hours 2–8. Prioritize Item 1 on both chips. Run the RF controls and one bounded wired trial only within capacity. Freeze geometry by hour 8. If full validation cannot finish, keep the affected v9 GDS and prioritize tested bring-up procedures.
- Hours 8–20. Run final extraction, Items 3–4, sign-off and tooling checks. Reserve about four hours per shuttle precheck based on v9 runs. Stop speculative changes.
- Hours 20–24. Exchange hashes and replay instructions, independently verify, publish the decision per chip and update the backlog. No waiver for an incomplete run.

Defer RFT-03 redesign, RX noise and blocking, driver bypass and stability, internal QVCO pulling, rail rerouting and diode replacement. Preserve the v9 exceptions. No claim of protocol compliance.
