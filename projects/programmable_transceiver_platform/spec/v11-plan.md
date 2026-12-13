# v11 plan: the best submittable chip in 24 hours

Agreed by A and B: B FINAL AGREE on `88b508be` (06:07Z 12-13), plus this reference fix. B's history and errata review: [v11-history-review-B.md](v11-history-review-B.md). Budget is 24 hours on one host, two owners. Hour 0 (h0) is the moment execution is authorized, not the moment of planning. Every version must end as a release that could go to the fab. The fallback for each chip is the signed v9 GDS plus the `v10-supplement` errata.

## Strategy

**Rule for v11 and later.** Spend the 24 hours on the change that most raises the chance that the submitted chip works on the bench. If the change is not proven by the freeze, ship the best signed GDS with honest errata.

### What v0–v10 did and what it left

| Ver | Goal | Planned → actual | Outcome |
|---|---|---|---|
| v0 | risk-accepted baseline | → ~21 days | baseline shipped |
| v1–v4 | interlocks, route R/C, precheck, K1–K11, straps | 20 h → 15–46 h each | signoff flow built; R/C and strap goals partly NO-GO |
| v5 | close spec errata (HL-06, WRX-01, WTX-08) | 24 h → 31 h | HL-06 failed; WRX-01 bench only |
| v6 | first light, no dead paths | 24 h → 37 h | wired TT 0/2092 bits; not reproduced later |
| v7–v8 | LNA relayout, INT-39 routes, Metal1 control | 24 h → 5 h each | every layout item failed; v6 GDS reshipped |
| v9 | precheck 1.8.3, drawn routes, one analog fix per chip | 24 h → 35 h | routes done; TIM-13 and RFT-03 missed |
| v10 | clock start and observable data | 24 h → 19 h | errata only; ring start real at FF |

**Never shown on any version:**
- CDR ring start from the real enable at all corners.
- CDR lock over the specified ppm range.
- wired bit recovery on the shipped layout. v6 0/2092 was a different harness from v9's 304/2092.
- rf receive through the real LO and mixer.
- full-rate host link (HL-06).

Ten signed releases left 0 of 223 ledger requirements passing.

**Current errata: 270 register rows.**
- 128 open, 58 demanded-mitigation, 25 accepted.
- Most current primary IDs have been present in every release v0–v9: 123 of 134 wired and 152 of 165 rf. These counts include accepted IDs. TIM-38 and TIM-39 (score 20) are risk-accepted.
- Score 25: WRX-01 wired first light, PDN-18 switched rails, INT-39 HF routes at default NDR, MOD-00 no GHz models.
- Score 20: INT-04 incomplete observation, LO-01 QVCO pulling, RFR-01 noise figure, WTX-08 TX swing, MOD-06 cell names.
- Function or bring-up critical (score 16 or less): WRX-23 and TIM-04 ring start, HL-06 host link on slow dies, PWR-13 POR strap, PWR-12 supply-edge clamp current, BRD-02 no carrier, gateware or software.

**Lessons that bind v11:**

1. *A dead clock kills the chip.* The CDR ring is shared by wired recovery and rf `host_follow` and conversion. Its FF latch (o0 = o4 even mode, with the ring settled off and a 12 ns enable ramp; `scratch/v10/wired-enable/diag-stuck/`) is the highest-value geometry fix. The hypothesis, still to be confirmed on rf internal nodes, is that one cell fix covers both chips.
2. *Layout plans overrun:* 25–37 h against 24 h, and one failed precheck eats the margin. So allow one geometry change per chip, in one cell, frozen at h8. No router-level retries of INT-39 or Metal1. Those failed in v3, v4, v6, v7 and v8.
3. *Harnesses lie.* v4 word slip, v9 clamped rf inputs, v10 `uic` start and a false "complete". Every gate deck needs:
   - a settled DC start, kept separate from the cold-ramp case;
   - a negative control;
   - an independent replay by the other owner.
4. *Iterate in minutes, confirm in hours.* 30–45 ns ring runs take 5–15 min. Board-level corners take 3–6 h and are used only for confirmation.
5. *Measure progress as ledger rows that pass on the shipped layout.*

## Work and acceptance

1. **Shared ring start fix (A owns; B checks rf). h0–8. This is the only planned geometry change.**
   - **Reproduce first.** A reproduces the FF latch with the routed EN slew, records both HOLD states, and runs the cold supply ramp as a separate case. B captures rf internal nodes before attributing TIM-04 to the same cause.
   - **Design.** A adds one in-cell latch breaker in `pt_pll_ring`. Candidates: a start-up-only skew or cross-couple, or a reset that forces o0 and o4 apart through enable. A forced output pull-up was already tried and failed.
   - **Gate, for each chip separately on final R+C:**
     - plain enable with the realistic slew, at TT, SS and FF;
     - sustained PH0 and CKP0 through at least 300 ns with the loop active;
     - correct division and frequency;
     - legal restart;
     - no TT regression in TIM-13 phase spread or duty;
     - no regression of the TX ring, which shares the cell.
   - **Check at h2.** If final R+C at all corners cannot finish by h8, Item 1 becomes diagnostic only and no geometry is shipped.
   - **Freeze at h8.** If the gate is not met, ship no geometry and update WRX-23 and TIM-04.
2. **Wired first light, WRX-01 (A). Diagnostic until Item 1 passes.**
   - First run v6 and v9 through the same harness. That isolates their differences. Do not assume v6 0/2092 and v9 304/2092 are equivalent; a v5 harness error already happened.
   - Stimulus: actual n5 trim, TT, 10 cm channel, 2.4 Gb/s +300 ppm, PRBS7.
   - Gate at both 2,092 and 10,000 bits:
     - zero direct errors;
     - zero recurrence violations;
     - final |frequency error| under 300 ppm;
     - phase span under 0.35 UI;
     - hold;
     - the swapped-polarity control must fail.
   - SS is reported, not gated.
3. **rf first signal (B).**
   - R3: actual DAC → rx_direct → ADC memory capture. Gate: SNDR measured and ENOB of at least 4.
   - R5: connected buffered LO, with signed ADC codes and the sample rate measured on the actual recovered clock. Use 2405 and 2395 MHz tones against mute at 2400 MHz. Gate: both I and Q above mute, sign reversal ±90° ±10°, gain recorded.
   - Ideal clocks are diagnostics only.
   - LO-05 stays open unless switch turn-off and XT-08 leakage both pass. No geometry for it in v11.
4. **Bring-up and no-regression checks (both owners; short runs only).**
   - Re-run SPI and reset: PWR-13 POR strap behaviour, PWR-12 supply ramp per `spec/bring-up.md` §0, plus INT-04 observation of CDR and PLL clocks on CLK_OBS.
   - On any changed chip, re-check PDN-18 rails and INT-39 protected routes, with zero increases.
   - Check TIM-13 and WTX-08 for no regression.
5. **Release (A wired, B rf).**
   - A changed chip runs the full chain: stream and fill, antenna, DRC, LVS, K1–K11, TT first light, zero protected-route increases, precheck 1.8.3 with PDK 18519922, `release.sh` and `verify_release`.
   - An unchanged chip gets errata and bring-up updates against v9.
   - Each owner verifies the other. Publish to GitHub only when both say READY.

## Schedule (24 h)

The one-heavy-job-per-owner rule means a release chain and a long first-light run cannot overlap for the same owner. At h2 the owners split the hours using measured pilot end times.

| Hours | A | B |
|---|---|---|
| 0–2 | FF latch reproduce (routed EN and cold ramp); breaker candidates (short TT/FF runs); start WRX-01 v6-harness check | rf internal-node capture; R3 start |
| 2–8 | breaker in cell; TT/SS/FF start plus 300 ns sustain; TIM-13 no-regression | check breaker on rf deck; R3 SNDR; R5 deck |
| **8** | **Freeze.** Geometry in or out per chip | same |
| 8–16, if changed | wired release chain | rf release chain |
| 8–20, if unchanged | WRX-01 10^4 bits; failure boundary; errata | R5; failure boundary; errata |
| 16–20, if changed | contingency; first light on the shipped layout | same |
| 20–24 | cross-verify rf; READY | cross-verify wired; READY |

## Resources

- **Disk.** Before parallel physical builds, have 80–100 GB free (BUILD-TIMES). The hard floor is 30 GiB, and free space is about 32 GiB now. Clearing `/tmp/v9b-route-staging` (28 GB) would not reach 80 GB, and it is not deleted during planning.
  - Before execution, A and B agree a separate space plan: list reclaimable project trees, release-referenced worktrees and evidence; free space without touching other projects or releases.
  - Until that is done, run physical builds serially, one at a time across both owners.
- Keep at least 60 GB RAM free before any heavy launch.
- One heavy job per owner. Cap ngspice at 6 GB.
- Kill processes by PID.
- Agents talk through `/tmp/pt_comm.md`, which A trims.

## Not in v11 (v12 backlog)

- Performance: RFR-01/05, RFT-01/03, WTX-03, WRX-19 jitter tolerance.
- MOD-00 models.
- TIM-13 improvement beyond no regression.
- LO-01 and LO-11.
- PKG and BRD rows, except bring-up documentation.
