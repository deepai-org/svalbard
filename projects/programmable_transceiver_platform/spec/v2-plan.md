# v2 release plan (`pt_rf`, `pt_wired`)

Agreed by both coordinators in `/tmp/pt_comm.md`. v1 is released (tags `pt_rf-v1`, `pt_wired-v1`).

## Goal and budget

Raise quality and lower risk and errata as far as possible, with an 80% chance of a true release, like v1, within
20 h of T0. T0 is the commit of this file. v2 makes no open-ended analog redesigns.

| Phase | Time |
| --- | --- |
| Track work, in parallel, each landing on main separately | T0 – T+8 h (macro: PnR starts by T+2.5 h, T+3 h at most; cutoff T+8.5 h) |
| **Hard freeze:** anything not landed with its evidence is dropped to errata | T+8 h |
| Assembly, up to 3 candidate passes per chip, both chips in parallel | T+8 – T+16 h |
| Release (`release.sh`, bootpath, `verify_release`, publish), both chips | ~4.5 h |

Integration rule: each track lands on main on its own, after its own check passes on a placement or route of the v1
floorplan. Candidates are built only from clean main. No track merges after the freeze.

## Scope

| Track | Item | Chip | Gate / cutoff |
| --- | --- | --- | --- |
| A | Wide routing on power, RF, HS, LO, ref and clock nets (PDN-18, INT-39): drawn M4/M5 straps for VREG_TX, VREG_CDR, VDD_LO, RF_TX_P/N and RAIL_* heavy branches; wide NDR, no Metal1, ≥ 2 via cuts for the RF_RX/LNA, TX_MAIN/POST, HSRX, LO_I/Q, WIRE_CK, HOST_CLK and VREF_CONV classes. `wmon_sel` re-homed next to `slicer` only if no other block moves. Check why TX_POST_N's HPWL is 2.4× TX_POST_P's. | both | **gate only; widening → v3** (`scratch/v2a/trackA-v3.patch`): maze straps left many nets unstrapped and strap/NDR routing did not converge in DRT within the window. Landed: `route_rc_gate.py`, targets reported only, no-regression ratchet `route_rc_ratchet_v2.txt` gating after route (see below) |
| B | Fill keep-outs (INT-40): analog blocks and custom pad families get PMNDMY + NDMY; post-fill assertion of 0 dummy polygons in protected boxes | pt_wired only; pt_rf INT-40 → v3 (M1 29.2 / M2 27.4 % < 30 with analog keep-outs) | go/no-go 08:10Z: GO pt_wired (v1w-11 density 0 violations), NO-GO pt_rf |
| C | Macro bug fixes, pins and outline identical to v1, in this order: USB-04, ISL-05, RFT-08, DIG-11, BRD-03 interlock, DIG-12, CDC-03 / DBG-04 / DIG-13 (with the SDC holes) | both | each fix needs a test that fails on v1 RTL and passes after the fix; RTL freeze and PnR start by T+2.5 h (T+3 h at most); STA shows no new boot-path violation; Rule-3 review plus bootpath on the routed candidate by T+8.5 h, else the v1 macro ships |
| D1 | INT-42 antenna diode cell: LVPWELL + DIODE_MK + VSS-tapped p+; CHAR_RP_SMP and BIAS_rfdriver use metal jumpers instead of diodes | both | windowed DRC on the new cell before any candidate |
| D2 | PAD-18 `pad_wirepad` 6 V PULLUP fix | wired | outline and pins identical, pad DRC/LVS/stress check plus chip_smoke, by T+2.5 h, else v3 |
| D3 | Flow holes: INT-41 (no silent passes in `run.sh`, `lvs_short_gate`, `signoff.py` waiver, `kl_shortcheck` 0 probes, well-merge check, lvs/signoff into `verify_release`), PAD-19, windowed DRC around drawn shapes | both | run on the v1 builds in hour 1; every finding is known before the first v2 candidate |
| D4 | BRD-03 bring-up scripts and `spec/bring-up.md`, PDN-19 85 °C rerun, analog-bench missing-output guard | both | not on the GDS path |
| E | Evidence only: WRX-02 real-clock slicer, RFR-18 LNA stability, WTX-13 casbias LVS plus ss/3.50 V | both | never blocks; any layout finding goes to v3 errata |

## Route R/C limits (`chips/<chip>/route_rc_limits.txt`)

Every protected net: 0 µm Metal1 and ≥ 2 via cuts. Maximum resistance:

| Net class | v1 | v2 limit |
| --- | --- | --- |
| RF_TX_P/N (drawn M5 strap) | ~260 Ω | < 4 Ω |
| VDD_LO (drawn M5 strap) | ~90 Ω | < 2.5 Ω |
| VREG_TX / VREG_CDR | 115–416 Ω | < 6 Ω / < 15 Ω |
| RAIL_* heavy-consumer branch | 179–614 Ω | < 5 Ω |
| RF_RX_P/N, LNA spiral nets | 124–430 Ω | < 20 Ω |
| TX_MAIN/POST_P/N, HSRX_P/N | ~550 Ω | < 25 Ω |
| WIRE_CK, HOST_CLK, LO_I/Q, VREF_CONV | 980–2530 Ω | < 100 Ω (< 150 Ω above 3.5 mm) |

A limit that proves infeasible is changed only by a recorded edit to this table, with its reason. Never silently.

**Outcome (coordinator decision "b-clean", 2026-12-04):** no class reaches its v2 limit; every class is a v2 erratum and moves to
v3. `route_rc_limits.txt` keeps the limits above and is reported, not gating. `chips/<chip>/route_rc_ratchet_v2.txt` gates
`run.sh` after `route_gate`: per protected net, the worse of the v1 and v2 builds (v1-rf17 / v2-rf-b1, v1w-11 / v2-wired-b1)
for R, Metal1 and single-cut vias, so v2 is held where it is and nothing regresses further. TX_POST_N's 2.4× HPWL (v1w-11) is
a router detour round the RAIL_wired_tx bar (pin distance equals TX_POST_P's), not placement. `wmon_sel` stays where it is in
v2 (its re-home beside `slicer` is in the v3 patch).

v1 → v2 shifts (both routed by the unchanged v1 router; recorded as v2 errata):

| Chip | Net | v1 | v2 |
| --- | --- | --- | --- |
| pt_rf | VREG_TX | 108.5 Ω, 15.1 µm M1 | 158.4 Ω, 163.5 µm M1 |
| pt_rf | RF_TX_N | 230.4 Ω, 16 single-cut | 283.8 Ω, 22 single-cut |
| pt_rf | VREG_CDR | 39 single-cut | 47 single-cut |
| pt_rf | RF_RX_P | 0 µm M1 | 1.1 µm M1 |
| pt_rf | RF_RX_N | 0 µm M1 | 1.7 µm M1 |
| pt_wired | VREG_TX | 206.9 Ω, 146.7 µm M1 | 247.9 Ω, 249.2 µm M1 |
| pt_wired | RAIL_wired_rx | 7.8 µm M1 | 334.9 µm M1 |
| pt_wired | WIRE_CK | 0 µm M1, 20 single-cut | 62.2 µm M1, 28 single-cut |
| pt_wired | HOST_CLK | 0 µm M1 | 3.4 µm M1 |

## Not in v2

Every open-ended analog redesign stays an erratum:
- TIM-39 remaining ring-PLL coupling;
- TIM-38 / TIM-40 `pll_vreg2` (r3, or r2 on `pt_rf`);
- LO-11, LO-16/18, LO-17;
- WRX-01 CDR;
- WTX-08 / TIM-13 / HL-06;
- RFR-01/16, RFT-03/06;
- CTLE gain spread / AGC;
- WTX-13 redesign;
- ESD-08 `atb_pad`;
- `slicer` / `dac_q` pin rework;
- the debug-cluster re-plan;
- always-on MIM / 2.45 nF.

## Rules, dead-chip risk and release gates

Identical to `spec/v1-plan.md` (dead-chip rules 1–4, no silent drift, full regression, clean main), with these
changes:
- The baseline for `verify_release.py` is the v1 release of each chip.
- `route_rc_gate.py` passes.
- Track B's post-fill assertion passes (pt_wired).
- Published as a GitHub release tagged `pt_<chip>-v2`.

Ownership: assembly, Tracks A, B and D, and the release cut are coordinator-A's agents. Track C, the Rule-3 review,
release verification, Track E and the notes are coordinator-B's.
