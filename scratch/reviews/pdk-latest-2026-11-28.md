# Latest GF180 PDK decks vs our pins (2026-11-28/29)

Question from the PDK maintainer: did we try the latest PDK, with fixes not yet in the precheck we run.
Short answer: on both chips' newest routed runs, the latest decks give exactly the same findings as our pinned shuttle
deck, item for item. None of our open DRC classes is a false positive fixed upstream. The shuttle's current precheck
(1.8.1) already ships these decks. Recommendation at the end.

## Versions

| What | Pinned here | Latest upstream (fetched 2026-11-28) |
|---|---|---|
| Project PDK (cells, models, `proj` deck) | open_pdks f6eeac7: fd_pv e766ad1 (2026-07-04), fd_pr b6866b8 | - |
| Shuttle deck used by signoff (`live`) and precheck 1.7.4 | open_pdks 792ef67: fd_pv a561909 (2026-10-17), fd_pr 5e4be87 | - |
| gf180mcu_fd_pv | a561909 | 0df548b (2026-11-17, PR #48) |
| gf180mcu_fd_pr | 5e4be87 | ad8d90a (2026-11-17, PR #57) |
| wafer-space/gf180mcu-precheck | 1.7.4 (9b4e7da, 2026-10-20), PDK 792ef67 | 1.8.1 (493be69, 2026-11-26), PDK 2fdf40d = fd_pv 0df548b + fd_pr ad8d90a |

Sources: github fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pv and _fd_pr, wafer-space/gf180mcu-precheck
(Makefile `PDK_COMMIT`), RTimothyEdwards/open_pdks 2fdf40d `gf180mcu/gf180mcu.json` (the fd_pv/fd_pr hashes).
The `live` deck tree (scratch/integration/signoff-gap/precheck/pdk_792ef67/drc) is byte-identical to fd_pv a561909
klayout/drc.

## Upstream changes since our pins

fd_pv a561909 -> 0df548b (DRC only; klayout/lvs unchanged):
- b0b775b (PR #42, the maintainer's fix for fd_pr issue #50): DF.6_MV, PL.4_MV, PL.5a_MV, PL.5b_MV ignore edges inside
  MVSD/MVPSD (10 V LDMOS, nfet/pfet_10v0_asym). We use no 10 V device (no MVSD/MVPSD layers or *_10v0_asym in the project).
- dd8ac45 (PR #49): V1.3c (and the other via 3c rules) stops treating 45-degree edges as end caps (false positives).
- bc4067e (PR #48): antenna ratio exactly equal to the limit now passes (`>` instead of `>=`).
- CI moved to KLayout 0.30.12.
fd_pr 5e4be87 -> ad8d90a:
- fill scripts: metal fill honours Metal1-5 blockage (xx/5); Poly2 fill avoids existing COMP dummy; thread count parsed as
  an integer; COMP fill now runs after Poly2.
- Xyce only: MOS-cap model uses c_length*c_width (was undefined l*w). ngspice models unchanged.
fd_pv e766ad1 -> a561909 (project pin -> shuttle pin, already known): DCF.1a moved into density, DF.11 and CO.5a/b
improved, dummy-COMP keep-out, LDMOS LVS fixes, LVS diode extraction and MOS derivations reworked, port checks.
The project's `proj` deck is therefore older than both the shuttle and latest decks. Signoff and the precheck already use
the shuttle deck (`live`), so nothing in signoff uses `proj` for the top.

## Rule-by-rule diff on our newest routed runs

Runs: pt_rf plan-rf13 (gds sha256 e1f96fde...), pt_wired fpw-18 (61e9d2c6...). Same KLayout 0.30.9 image, same options
(variant gf180mcuD, 2 workers); only the deck tree differs. Pinned pt_rf results are the run's own drc/ (same sha256);
the others were rerun here. "Items" = the report items (polygon plus ratio values) compared one by one.

| Chip | Deck | Pinned a561909 | Latest 0df548b | Items only pinned / only latest |
|---|---|---|---|---|
| pt_rf | main (all,-antenna,-density,-cup) | 6: V4.1 4, MT.2a 2 | identical | 0 / 0 |
| pt_rf | antenna | 10: ANT.3 4, ANT.4 5, ANT.12 1 | identical | 0 / 0 |
| pt_rf | density (before fill) | 1336: DCF.1a 1333, DCF.1b 1, M1.4 1, M2.4 1 | identical | 0 / 0 |
| pt_wired | main | 4: MT.2a 3, MT.2b 1 | identical | 0 / 0 |
| pt_wired | antenna | 37: ANT.4 27, ANT.5 6, ANT.3 3, ANT.12 1 | identical | 0 / 0 |
| pt_wired | density (before fill) | 859: DCF.1a 856, DCF.1b 1, M1.4 1, M2.4 1 | identical | 0 / 0 |

The KLayout antenna reports list a finding's ratio properties in varying order between runs. Compared as polygon plus
the set of values, they are identical. No new findings and no removed findings on either chip. Our open classes (V4.1,
MT.2a/b, ANT.3/4/5/12) are not rules the upstream fixes touch, and no item sits at a ratio exactly equal to its limit.
None of them is a false positive fixed upstream.

LVS: not rerun. The fd_pv LVS deck is unchanged from a561909 to 0df548b. Our chip-level LVS (signoff/lvs/top_lvs.py and
top_lvs_bb.py) is the project's own metal extraction and does not use the PDK LVS deck. The block-level device LVS
(precheck/block_lvs.py) uses the PDK deck of 792ef67, which is the same as latest.

## What the tapeout precheck will run

wafer-space/gf180mcu-precheck main = tag 1.8.1 (2026-11-26). The README names no required version. The shuttle runs
the precheck itself, so assume the latest tag at submission. 1.8.1 against our 1.7.4:
- PDK 2fdf40d (fd_pv 0df548b, fd_pr ad8d90a): the decks diffed above, so the maintainer's fixes are in it.
- New layer checks in CheckSize (1.8.0): forbidden Via5 82/0, MetalTop 53/0, ESD 24/0, FuseWindow_D 96/0. Required:
  GUARD_RING_MK 167/5. Layer census of plan-rf13 and fpw-18: none of the forbidden layers is present; GUARD_RING_MK
  comes from the seal ring. Both chips use FuseTop 75/0, which is GF180's MIM top plate (option B); it is allowed.
- ID cells: same four cells at the same fixed positions (only reformatted).
- LibreLane bumped.
The full 1.8.1 flow has not been run on a chip yet. Its environment is being built (scratch/integration/signoff-run/pc181)
and the release flow (integration/release/release.sh) uses it.

## Top metal (for KPEX / extraction)

The run uses the 11 kA top metal: Metal5 is the top metal of the 5LM stack, 1.1 um thick. Precheck 1.7.4 and 1.8.1 both
refuse any PDK other than gf180mcuD and run every deck with variant = gf180mcuD. fd_pv options.rb maps gf180mcuD to
metal_top 11K, MIM option B, 5LM. The open_pdks gf180mcuD nodeinfo says "5 metal layer backend stack + 1.1um thick top
metal". Sent to the audit agent.

## Recommendation

- Do not move the project PDK pin (f6eeac7) for this. Nothing in the latest decks changes any finding on either chip,
  and the cells and ngspice models are unchanged.
- Point the signoff `live` deck and the release precheck at what the shuttle runs now, precheck 1.8.1 with PDK 2fdf40d.
  The fd_pv difference from today's `live` deck has zero effect on our runs (above), so this costs nothing and removes a
  version gap at submission. The release flow already defaults to 1.8.1.
- Fill: the 2fdf40d fill scripts honour Metal blockage and avoid Poly2 over COMP dummy. Our GDS has no Metal*_BLK
  shapes (the stream drops BLK purposes), so only the Poly2 change could matter. Worth switching the release fill to the
  2fdf40d scripts once one release has passed with both, to compare.

Not done: LVS reruns (deck unchanged, see above); a full 1.8.1 precheck run (pending its environment build).
