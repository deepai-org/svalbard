# v3 release plan (`pt_rf`, `pt_wired`)

Agreed by both coordinators in `/tmp/pt_comm.md` (v3-P1 to v3-P4 and the amendments). v2 is released (tags
`pt_rf-v2`, `pt_wired-v2`).

## Goal and budget

v3's centre is **finding and fixing dumb mistakes that could ruin the chip**. Precheck catches DRC; it does not catch
a chip that is DRC-clean but dead. Quality upgrades follow, each with its own gate and a fallback to v2's behaviour.
The target is an 80% chance of a true release within 20 h of T0, where T0 is when v3 work starts.

| Phase | Time |
| --- | --- |
| Chip-killer checks K1–K11 on the shipped v2 GDS; precheck 1.8.2 on the v2 GDS; tracks 1–5 in parallel, each landing on main separately | T0 – T+7 h (checks done by ~T+3 h) |
| **Hard freeze:** any P0 finding must be fixed by now, or v3 stops and is re-planned; anything else not landed with its evidence becomes, or stays, an erratum | T+7 h |
| Two candidates per chip in parallel: **safe** (v2 routing + P0 fixes + tracks 1, 2, 4, 5) and **straps** (safe + track 3, only if its go/no-go passed) | T+7 – T+11 h |
| Release (`release.sh` on precheck 1.8.2, K-check re-run on the final GDS, bootpath, `verify_release --baseline v2`, publish) of the passing candidate with more scope | ~4 h, done by ~T+15 h |

Lessons from v2 applied here:
- **Safe candidate:** one is always built at the freeze.
- **New routing:** tried on a small region first.
- **Fill changes:** pass the targeted precheck DRC and the dummy-short check, not only the density check.

## Chip-killer checks (P0)

Each check runs on the shipped v2 layout, independent of the flow that built it, and is first run against a seeded
defect that it must catch: break 1 pin, short 1 rail, flip 1 OE, put 1 `03v3` device on a 5 V pad, or short 1 dummy
tile. Each report gives what was scanned (count), the seeded-defect result, and the findings.

A finding is either **P0** (must be fixed before the freeze) or **real but survivable** (an erratum with its reason).
No finding is dropped silently.

| # | Check | Owner |
| --- | --- | --- |
| K1 | **Full-binding top LVS (VER-KL2):** every instance bound, including provider pads, `pad_por_bypass` and the macro `c_*` and supply pins. Fails on any unbound instance or non-bond single-pin net. | B |
| K2 | **Supply continuity and shorts, from the GDS (not the DEF):** every block's VDD/VSS/rail pin reaches its pad through metal; no rail-to-rail short; each switched island really behind its switch; IR on every hook (PDN-13). | A |
| K3 | **Pad ring vs the board:** GDS pad labels and types match the bond map, the COB carrier netlist and the firmware pin table; every supply pad family has its clamp; only pad metal under openings (wedge bonding); no `03v3` device on any 5 V-capable pad node, scanned on every pad family including `atb_pad` and `ocd_io`. | A |
| K4 | **Boot path:** full extraction, ngspice POR → reset → SPI write/read-back at ss/tt/ff, POR_BYPASS default pull (INT-34) and RESET_N/SCLK sequencing (PWR-13). Run on the hash-matched unfilled GDS; K10 proves the filled GDS is electrically the same. | B |
| K5 | **Floating gates and undriven nets:** top-level hierarchical connectivity (0 unbound instances, 0 floating top inputs, enables or ties) plus a scan of every shipped block and pad netlist (0 floating transistor gates). | A |
| K6 | **Shuttle format:** top cell name, die size vs slot, seal ring, forbidden layers, label layers and origin, against template 1.6.2 / precheck 1.8.2. Cross-chip mix-up guard: each chip instantiates its own v2 digital macro (rf `7a6ff91a`, wired `77f10d5f`) and its own blocks (rf: `lna`, `rfdriver`, `qvco`; wired: `wiredtx8`, `ctle`, `slicer`), matching the `chip_smoke` CHIP_ID read-back. | A |
| K7 | **Stale errata:** INT-32/33/34/38, PDN-12 and INT-36/37 are closed only if K1–K5 show them fixed in the v2 GDS, with hash-matched evidence cited; A reviews. | B |
| K8 | **Well, bulk and latch-up:** no wrong-domain bulk ties (switched-island PMOS NWELL on always-on VDD; 5 V pad `pfet_06v0` NWELL on 3.3 V); no floating or untapped NWELL/DNWELL/LVPWELL islands, including `rfdriver`, `pt_ctle`, `pad_wirepad` and the INT-42 diodes; guard-ring and substrate-tap distance at ESD devices and pads. | B |
| K9 | **Pad direction, polarity and reset state:** IE/OE/PU/PD/CS on every provider pad (no inverted or tied-off OE on outputs, IE on inputs); safe idle pulls (SPI_CSN high, RESET_N high, POR_BYPASS low, no H2D contention at reset); no P/N swap pad ↔ analog ↔ macro on RF_TX, RF_RX, LO_I/Q, TX_MAIN/POST, HSRX, USB_DP/DN, REF_IN and AUX_CLK; every test, bypass, PA and ATB switch off at reset. | B |
| K10 | **Fill does not touch real nets:** on the final filled GDS, dummy fill (COMP, Poly2, Metal1–5) touches 0 real nets, there is 0 fill in bond openings, and the `--fill-assert` count is 0. | A |
| K11 | **Back-powering and power sequence:** a pad the board or host drives while the chip is unpowered (host FPGA I/O, USB D+/D−, REF_IN/AUX_CLK, SPI) must not raise VDD enough to half-boot or latch up the chip, and 5 V-capable pads stay safe with VDD = 0 (ngspice of pad + clamp + rail cap, VDD floating). The board power-up order is checked against `spec/bring-up.md`. | A |

## Tracks (P1)

| Track | Item | Chip | Owner | Gate / cutoff |
| --- | --- | --- | --- | --- |
| 1 | **Precheck 1.8.2 / PDK 90e033ba.** Run 1.8.2 on the v2 GDS of both chips at T+0. Diff our placed `gf180mcu_ocd_io` cells and the fill scripts against 90e033ba by T+0.5 h. If the pads changed, re-import them and check pins, outline and ESD (B review), then pad LVS, top LVS and bootpath. | both | A | Hard release gate. A pad re-import lands before the freeze. DRC workarounds made unnecessary by the false-positive fixes are listed; one is removed only if the 1.8.2 run proves it unneeded. |
| 2 | **INT-40 on pt_rf:** analog keep-outs plus a dense Metal1/Metal2 refill (`scratch/int40-rf-v3.patch`). | rf | A | By T+2.5 h on the v2 pt_rf build: density, a targeted 1.8.2 main DRC (dummy metal, Metal1, Metal2, COMP) and K10 all clean. Fallback: `KSET=rf`, and the erratum stays. |
| 3 | **Power straps and hooks (PDN-18, PDN-13):** drawn M4/M5 straps for the p1-proven trunks (RF_TX_P/N, VREG_TX, VREG_CDR, VDD_LO, RAIL_rf_tx, RAIL_pll, RAIL_lo/lod/conv, RAIL_wired_rx, RAIL_wired_cap); multi-cut hooks for the 15 unplated island-switch VDD / heavy VSS pins (HOOKMC, `hook_em.py` rerun); `wmon_sel` re-home. No `rc_ndr` / DRT NDR. | both | A | Full place and route by T+2.5 h. DRT over 90 min is killed, the congested strap is pruned, and it gets 1 retry. Go/no-go at T+5.5 h needs all of the following, or v2 routing ships: place lint (≥ 2-cut Via4 at every strap end), route gate 0 shorts, LVS by name, and no net worse than v2. A net that gets worse means its strap is pruned. On a go, `route_rc_ratchet_v3.txt` = min(v2, new). |
| 4 | **Owner-B gates and records:** checks K1, K4, K7, K8 and K9. Also INT-41: explicit `risk_ids` on the remaining `performance-requirements.json` rows, then the prefix / MOD-00 fallback removed from `verify_release.py`, in one commit with a negative-control selftest. Also the TIM-40 bring-up sequence (ngspice, ≤ 1 h), the PDN-19 trim ceiling (≤ 3.45 V), the PAD-19 `pad_tlp` disposition and the RFR-18 disposition, recorded in `notes-{rf,wired}.md`. | both | B | Gate checks are not on the GDS path, except that `pad_tlp` is wired only if a trial hook is clean. |
| 5 | **`island_support` safety cells, pin-identical:** ESD-08 `atb_pad` (6 V devices, series poly R, secondary clamp) and the PDN-19 `iso_clamp` / `iso_clamp_x4` (gated input, no crowbar). | both | B (agent) | `iso_clamp` is in the always-on domain, so A does the dead-chip review before placement, and bootpath plus `chip_smoke` re-run on the candidate. Cell DRC/LVS clean and outline and pins identical by T+5.5 h, else the v2 cells ship. |
| S2 | **Stretch: gentle signal widening (INT-39):** M2 0.56, M3 1.0, M4 2.0, M5 2.4 µm, standard vias with taper, no Metal1 rule, on RF_RX, TX_MAIN/POST, HSRX, HOST_CLK and WIRE_CK. | both | A | Only if track 3 passed by T+3.5 h and no K finding is open. One 90-min trial; any DRT overrun or regression drops it. Never delays the freeze. |

B also runs an independent `verify_release.py --baseline v2` on both chips before publish.

## Not in v3

- **TIM-40 regulator redesign:** evidence only (the bring-up sequence).
- **TIM-38 r2 on pt_rf:** it moves `isw_pll` 1–2 mm.
- **Full Track A widening** with DRT NDR and 2-cut vias on signal pins.
- **Block redesigns:** LO-16, LO-17, RFR-01, WTX-08 and TIM-39.
- **Macro re-harden and the template 1.6.2 LibreLane update:** the macro is flat, so the SPEF and blockage fixes do not apply.
- **New analog pad options:** v4.
- **MOD-05/06 evidence clean-up:** only where K7 needs it.

## Release gates (each chip)

1. No open P0 finding from K1–K11; every other finding is an erratum with its reason. K1, K2, K3, K5, K6, K8, K9 and K10
   are re-run on the **final v3 release GDS** before publish (K4 and K11 too if any pad or always-on cell changed).
2. Official wafer.space precheck 1.8.2 through `release.sh`: every check 0.
3. LVS by name with no shorts, K1 full-binding LVS clean, route gate 0 power-grid shorts, route R/C ratchet passes.
4. `verify_release.py --baseline v2` READY with 0 regressions. `ERRATA.md` and the ledger are regenerated from the
   risk register.
5. Published as a GitHub release tagged `pt_<chip>-v3`.

## Outcome (2026-12-05, published `pt_rf-v3` / `pt_wired-v3` at `06d79739`)

Every track ran to its gate; where a gate failed, the plan's own fallback shipped. Nothing was relaxed outside these rows.

| Item | Result |
| --- | --- |
| K1–K11 | All run on v2 and re-run on the final GDS; every P0 found was fixed (K2 single-cut hooks, wired `pad_wirepad` stale data, rf SPI coupling, antenna on both chips). Remaining findings are errata (PDN-13 hooks: rf 5 pins incl. `iso_clk_obs.VDD`, ruled survivable by coordinator-A 23:2xZ; wired 2 pins). |
| Track 1 | Done: both chips pass precheck 1.8.2 with every check 0. |
| Track 2 | NO-GO by its gate (dense refill put dummies in pad openings, caught by K10); fallback `KSET=rf` shipped, INT-40 stays open on rf. |
| Track 3, hooks half | Done: multi-cut hooks / drawn plates for all heavy pins (`c22c8f50`, `279e5058`), place lint fails any heavy pin without one. |
| Track 3, trunk straps | NO-GO by its T+5.5 h gate: rf route gate short (VSS hook into pdn), wired LVS short (HSRX_N to VSS). Fallback v2 routing shipped as planned; PDN-18 stays open, deferred to v4 (code: `scratch/v4/trunk-straps-stash.patch`; t1 trial showed 10–60x lower R on the weak trunks). |
| Band exception | rf RAIL_lod +33 % vs `route_rc_ratchet_v2` (worst-pair metric, K2 passes); recorded with a bring-up check in PDN-18. |
| Track 4 | Done (B): K1/K4/K7/K8/K9, INT-41, TIM-40/PDN-19/PAD-19/RFR-18 dispositions in `notes-{rf,wired}.md`. |
| Track 5 | Done: `atb_pad` and `iso_clamp` ship natively on both chips; ESD-08 closed, PDN-19 crowbar fixed. |
| S2 widening | Not attempted: its precondition (track 3 passed) was not met. INT-39 stays open, v4. |

v4 carry-overs: trunk straps, an extracted-path R/IR gate (the route R/C metric is an index, not ohms), `route_gate` for non-pdn shorts, `chip_antenna` as a `run.sh` gate, bootpath `gen.py` antenna diodes.

**Scope decision (user, 2026-12-05 ~19:20Z):** v3 as published is final; no v3.1 release. The deferrals above (track 3 trunk
straps / PDN-18, S2 / INT-39, track 2 / INT-40 on rf) are accepted and carried to v4. A strapped build that passes every
track 3 gate exists on main as `2f0e6d11` (rf `ec16ae4d`, wired `0db11649`; LVS 0, antenna 0, v2 band in, strap rails
−84 to −98 % R) and is the v4 starting point. Its v3.1 release checks were stopped part-way; known from them: rf K2IR gains
`prescale_conv.VSS` (strap re-slot dropped the plate; keep the plate in v4).
