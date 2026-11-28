# Veteran review 2 (2026-11-28): actions

Expert answers to the nine questions on extraction, RF wiring resistance, mirror bias, corner acceptance, the IR budget, router current, clamp oscillation, PDK pinning and review targets. The user supplied the answers ("treat with a grain of salt"). Actions, with owners:

## A. Extraction must be qualified before more RF decisions (top priority)
- Magic `extresist` defaults that can hide resistance:
  - nets below a 10 ohm estimate are not resisted;
  - the delay threshold is 1 ps;
  - resistors under 1 ohm are pruned;
  - the initial estimate excludes contact resistance.
  For diagnostics, remove the selection cutoffs and disable pruning and simplification. This probably explains the nets that got no resistance (term_buffer LOCAL_OUT, TOP/BOTTOM; pt_termination's standalone TERM_VCM).
- `extresist tolerance` has been ineffective since 8.3.653, and our runs used `tolerance 0.001` on 8.3.678. `extract do resistance` changed in 8.3.597. Every recipe must match the binary version.
- Build a qualification suite from our own layouts:
  - straight wires on each metal;
  - a single cut, via arrays and full stacks;
  - branched rails;
  - our real 1/2/4/8-finger devices;
  - rotated and hierarchical copies of the above.
  Compare terminal-to-terminal R with R_sq·L/W and R_cut/N. Check finger topology: gate poly must not be chained finger to finger.
- Consistency checks:
  - with parasitic R shorted, the device connectivity is unchanged;
  - device W/L/nf/m are preserved;
  - no double counting with the compact model;
  - testbench global supplies do not bypass the extracted network;
  - there is a coverage check on critical nets.
- Independent cross-check: the KLayout R-network extractor, or KPEX's 2.5D engine with GF180 technology data, not KPEX's Magic backend. Verify its stack against the shuttle's.
- Owner: R+C audit agent. Re-derive the R+C verdicts for rfdriver, lo_txbuf, lo_mmd, pll_vreg2, termination, rxmix, ctle and lo_vreg on the qualified flow.

## B. 60 mA rfdriver stage
- Error is about (gm/I)·ΔV. With a 5 % current-error allocation, the allowed source-to-reference difference is about 2.5–5 mV.
- Order of fixes:
  1. reduce the source-return gradient;
  2. a local replica or reference per output group;
  3. Kelvin sensing;
  4. degeneration, at a cost of about 350 mV for 8x.
- SS is not the complete RF worst case. Include pad, bond, carrier and matching tolerances.
- The i13 acceptance (−1.8 dBm at ss/3.50 V) stands only if the qualified extraction confirms it and the reduced power still serves the planned experiment. Revisit after A.

## C. IR budget
- 10 mV per connection stays as a screening flag. Each sensitive block's real allocation comes from supply and reference perturbation sweeps (the power agent's sensitivity work).
- The budget is end to end: VDD loss plus VSS rise. The differential reference shift is the quantity that matters for mirrors.
- The dynamic check is separate (E12 transient).

## D. Clamp (PWR-12)
- Before treating the thin-bench oscillation as a numerical artefact:
  - check timestep convergence (smaller max step, tighter tolerances);
  - compare trap and Gear integration;
  - plot the trigger nodes and the limiter state.
- Keep the low-damping case as a documented sensitivity case.
- Owner: power agent.

## E. PDK pinning
- Keep the submission environment reproducible and run the newest deck alongside it.
- A real violation found by the newer deck gets fixed. A false positive gets a testcase and a ruling.
- Ask the shuttle: which revision does final acceptance use, and does fix X apply to our run?
- Owner: precheck agent (task already running).

## F. Review targets
- Startup and recovery from discharged and partially charged states, including brownout.
- Partial-power states: FPGA first, analog absent, test bus driven.
- Review the DRM "Rules not coded" appendix (drm_16) deliberately.
- The submitted GDS must be the checked GDS (the signoff sha already does this; keep it).
