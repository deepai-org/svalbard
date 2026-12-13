# v11 Item 1: CDR ring start (shared `ct_ring9`)

Result: **gate not met. No geometry ships in v11.** Both chips stay on the v9 GDS.

## What was tried

The fix doubles the cross-coupled keepers in `ct_ring9` from 1u/2u to 2u/4u: KN=2 and KP=4 in `analog/timing/fastcells.py` `ring9()`. That is 8 keeper pairs, 16 devices. Cell diff: `ct_ring9-kx2.diff`.

All runs use the routed R+C `pt_pll_ring` deck. The ring is settled off, then EN ramps in 12 ns (10 to 22 ns). Directories are under `scratch/v9/cross-verification/ring/v10/`; the decks and per-run `summary.json` files are in `runs/`.

| Run | Corner | Loop | Result |
|---|---|---|---|
| late-slow-ff (v10) | FF | off | o0 = o4 even-mode latch (the v10 erratum) |
| kx2-ff | FF | off | 14 PH0 rises from 20.5 to 42.3 ns; o0 and o4 complementary. **Latch removed** |
| kx3-ff | FF | off | 13 rises; latch removed |
| kx2-tt / late-slow | TT | off | 8 rises vs 9 baseline; about 5 % slower |
| kx2-ss / late-slow-ss | SS | off | 3 rises vs 4 baseline; open-loop VCTRL drift stalls both |
| **kx2L-tt** | TT | **on**, 300 ns | 90 rises, last at 298.7 ns; **gaps** of 30.8 ns at 70.9 ns, VCTRL min 0.65 V |
| **kx2L-ss** | SS | **on**, 300 ns | 77 rises; gaps of 40.0 ns at 37.3 ns and 20.1 ns at 77.3 ns, VCTRL min 0.67 V |
| **baseL-tt** | TT | **on**, 300 ns, original keepers | 91 rises; **gap of 53.9 ns at 55.6 ns**, VCTRL min 0.56 V |
| kx2L-ff | FF | on | ngspice stalled at 102.6 ns, timestep about 10 fs. Rerun kx2L-ffa (gear, reltol 5e-3, vntol 1e-3, abstol 1e-8): 132 rises to 299.1 ns, 691 MHz over the last 50 ns, but a 16.9 ns gap at 57.0 ns (same acquisition-stall class) |

B found the gaps independently (`ffc92d37`, `scratch/v11/peer/wired_clock.py`).

## Finding (new erratum, for both chips' shared CDR ring)

During acquisition after this enable, the PLL drives VCTRL below the ring's minimum oscillation voltage, about 0.6 to 0.75 V. The ring stops for 10 to 54 ns and then restarts. The shipped keepers do this too (baseL-tt), so the keeper change does not cause it, and the 2× keepers are no worse.

The gate requires sustained PH0 and CKP0 through 300 ns with the loop active. It fails with and without the fix.

## v12 candidate

Two changes together:
- keepers 2×, which removes the FF even-mode latch;
- a VCTRL floor or clamp at or above the ring's minimum oscillation voltage, or acquisition from VCTRL preset high.

Gate both on the same settled-off deck at TT, SS and FF.

## Layout readiness (proven, unused)

A cell-content swap of `pt_pll_ring__ct_ring9` inside the published `pll_ring.gds` (`tools/swap.py`) gives:
- the same bbox and 43 cells;
- XOR against the published cell only on COMP, poly, implant, contact and Metal1 at the keeper sites.

Read-back LVS (`tools/_v11_block_lvs.py`, which is `block_lvs.py` with the canary image swapped for the compat image) matches the published baseline except NMOS l=0.28 W +8 µm and PMOS +16 µm, with 804 devices in both. Magic's "top level failed pin matching" also appears on the unswapped published macro.

Block DRC under P, L, X1 and X2 (main, antenna and Magic): 0. See `pll_ring-kx2.drc.json`.

The chip-level swap of the same cell in the v9 wired run (`tools/chipswap.py`):
- leaves `pt_pll_ring_core__ct_ring9` (TX) untouched;
- keeps the bbox and 2169 cells;
- produces chip GDS sha `c922aad8`.

The run copy was deleted for disk space. It can be reproduced from `v9-wired-six-a` with the script.

`run_timing.py` regeneration of `pll_ring` does not reproduce the published macro: its bbox and cell count differ. Use the cell swap, not a regeneration.

## Tool images

These pinned images are no longer on the host:
- `svalbard/librelane-gf180-canary:2026.08`
- `hpretl/iic-osic-tools@89641950`
- `bd7a702b`

Substitutes used: `svalbard/gf180-canary-compat:2026.12` (digital/Magic) and the guarded `490e0fc7` image (KLayout 0.30.9, ngspice). `analog/gds_uniquify.py` now defaults to `490e0fc7`, as the rest of the signoff chain has since `e239a65d`.
