# pt_wired v1 floorplan / assembly plan

Owner: pt_wired floorplan agent. Scope: `spec/v1-plan.md` items 3-9 for pt_wired, dead-chip rule 4, the 8 DRT left on
main. Base: v0 = fpw-32e (`pt_wired-v0`). Work on `main`, small commits; gates per candidate: place lint, preroute, route
gate 0, LVS by name without shorts, KLayout DRC + antenna 0.

## 1. Blocks to place (outline and pins first, from the owner; nothing is placed on a provisional outline)

| Block | Item | Owner | v0 | v1 change | Status |
| --- | --- | --- | --- | --- | --- |
| `pt_termination` r4 + `pt_usb_gndsw` r1 | 4 (WRX-24) | wired-rx | r4 + r1 already placed (usb_gndsw E of pad_usb) | Ron 2.2 ohm; TERM_VCM drawn strap broken in v0 (pad_usb pins moved); route <= 0.3 ohm pin to pad | FROZEN: termination c19445d7 (119.92 x 283.04), usb_gndsw cf41bc09 (52.40 x 32.80); both already mounted |
| `term_buffer` v1 | 5 (WTX-12) | rc-fix | v0 cell | 207.24 x 479.56 um (+50.4 east), Metal5 pins VDD / VSS / BIAS / ENABLE, OUT / REF point labels on trunks | FROZEN: buffer_compensated_flat sha 4eeffd1a |
| `pt_wiredtx8` antenna patch | 9 | rc-fix | in v0 (f1bfedf7) | fold into the generator (diodes before dummy fill); INT-37 LVPWELL step on top | use f1bfedf7 until folded |
| `pt_ctle` WRX-20 | 3 | analog-blocks | v0 cell | follower / bias fix | outline asked |
| `pt_pll_vreg2` r2 | 6 (TIM-38) | rc-fix | r1 | option 1, 480 x 505; caps not settled | NOT frozen (on hold): reserve 480 x 505, published r1 add1eb9e |
| `pt_pll_ring` TIM-39 | 7 | rc-fix | v0 | internal DN routing, outline / pins expected unchanged | NOT frozen, fix not started: plan on r9v 2e013ad0 (220.77 x 793.53) |
| digital macro round 4 | 1 | macro | v0 macro | new abstract | asked |

## 2. Power delivery (item 8)

- Core decap: fpw-32 has 82 MOS decap cells, 2745 pF (>= 2.45 nF), all on always-on VDD / VSS. decap_fix_04..07
  (FIXED_DECAP slot x 2453-2953, y 960-1440) float: find why (probe their rails against the grid in that slot).
- Grid MIM: 0 in v0 (MIM_GRID off). Only if rule 4 leaves room (section 3).
- VSS plates for `wordclk_rx`, `slicer`, `rx_aux_clk` (on 0.56 um hooks in v0): back on plates once the plate code is
  the fixed main version (pdn_live per-net flood, other-net guard); each needs a pad-fed landing, else a local stitch.
- Debug-cluster re-plan (vco_replica VSS 58.5 mV, 7 unlanded pins): v0 reverted it because its routing joined VSS to
  RAIL_debug (cause not found). Re-apply only after the join is found on a placement-only + route test.

## 3. Dead-chip rule 4 (oxide short in decap)

- Always-on decap today: 2745 pF MOS (about 0.6 mm2 of 3.3 V gate oxide at ~4.6 fF/um2) directly on VDD / VSS.
- The limit is A_max = -ln(1 - P) / D0 for an allowed dead-chip probability P. GF180 MOS / MIM defect densities are not
  in the repo: to be supplied (coordinator / PDK docs) before the limit is computed and recorded here.
- If 2.45 nF does not fit under A_max: move decap onto the switched rails behind the island switches (RAIL_wired_*,
  RAIL_pll, RAIL_debug), and/or build the rest from series-ballasted sub-cells (each shorted sub-cell limited to tens of
  mA), within the PDN budget.

## 4. Routing

- 8 DRT on main, none into the pdn: near isw_wired_cap / RAIL_wired_cap, s_pg_wired_cap, VDD__HK73.
- v0 fixes to make generic: ISO pin router blockage (every open `>-` output pin becomes a blockage), TERM_VCM strap
  (drawn from the new pad pins).

## 5. Order

1. Outlines from the owners (section 1); dead-chip D0 numbers.
2. Baseline v1 run on main as is: reproduce the 8 DRT, decap_fix float, plates.
3. Fix DRT, decap_fix, plates; rule-4 decap split; place changed blocks as they land.
4. Gates; hand-off.
