# v9 Item 3 (wired, shared by both chips): TIM-13 ring phase spacing

**Cause.** `ct_ring9` r9w ASYM_RESET put the N1 clamp (C0b) gate on P1, so in operation C0b was a 0.5 µm pull-down on N1, on stage 0 only. Schematic `pll_ring_core`, tt: 29.7 ps (0.12 UI) worst spacing error; shipped R+C: 64.6 ps.

**Fix.** C0b removed (`fastcells.py`), with the column pitch kept, so `ct_ring9` keeps its outline (83.7 × 49.1 µm) and pins (pins.json identical). N1 stays unclamped while P1 is clamped low, so the start-up is still differential. The new cell replaces the `ct_ring9` copy inside both shipped PLL GDS files; the KLayout XOR against the old copy is limited to the C0b area (x 16.7–18.3 µm). LEF/outline/pins unchanged; the v1 ATB_VCTRL hand edit is kept.

| Check | Result |
|---|---|
| ct_ring9 | DRC 0, LVS unique, 71 devices (was 72) |
| pll_ring_core.gds (sha256 ee3b1488…) | KLayout precheck-1.8.3 deck: same 8 block-level categories as shipped; netgen vs sch (C0b removed): match uniquely |
| pll_ring.gds (sha256 c5bf0dfa…) | same DRC categories as shipped; netgen: same pin-order result as the shipped-GDS control, one device fewer on each side |
| R+C (rcx.py qualified recipe, 178/178 nets resisted, ground C error 0) | control reproduces shipped 293.9 MHz / 64.6 ps exactly |
| Schematic, pll_ring_core | worst error 0.7 / 4.5 / 0.7 ps tt/ss/ff; +16 fF per ring node 2.3 / 3.9 / 0.1 ps; ss re-enable restarts |
| **R+C, tt, VCTRL 1.0551 V** | **297.3 MHz, 36.8 ps (0.087 UI); shipped 64.6 ps** |
| R+C ss / ff / tt VCTRL 1.6 V | 145 MHz 91.5 ps (0.10 UI) / 503 MHz 15.1 ps / 774 MHz 21.0 ps; ss re-enable restarts |

**TIM-13 stays open.** The remaining error is layout: P0/N0 (the twist route) carry 3–8 fF more than the other ring nodes. Matched capacitance gives 24.3 ps; a per-stage set (2.1/0/6.9/16.6 fF on stages 0–3 on top of that) gives 18.6 ps at 269 MHz. That needs ring-cell growth and a PLL re-layout (losing the v1 hand edits), out of v9 scope.

Tools: Magic/Netgen/KLayout/ngspice in `svalbard/gf180-canary-compat:2026.12` (env/images/gf180-canary-compat). The pinned canary and iic-osic-tools images are no longer on the machine. A control rebuild of the unchanged ct_ring9 with it is byte-identical to the committed files.
