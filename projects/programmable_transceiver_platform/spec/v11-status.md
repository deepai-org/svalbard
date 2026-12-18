# v11 status and handoff (2026-12-15)

v11 is done. Both chips are released and published.

**Fabbed chips:** the GDS in fabrication (wafer.space Run #3) are the 2AMLogic fork's rf v12 and wired v13, each v11 plus one cell. See [fab-run3.md](fab-run3.md).

| Chip | Release | GDS sha256 (prefix) | Release check |
|---|---|---|---|
| pt_wired | https://github.com/deepai-org/svalbard/releases/tag/pt_wired-v11 | bfc44723 | `scratch/v11/release/verify-wired.txt` READY |
| pt_rf | https://github.com/deepai-org/svalbard/releases/tag/pt_rf-v11 | e13e3525 | `scratch/v11/release/verify-rf.txt` READY |

The GDS files are only in the GitHub release assets; they are not in git. Both tags point at 7bbada15.

## What changed from v9
There is one ECO, in `pt_pll_ring` (the shared CDR ring), on both chips:
- `ct_ring9_kx2`: keepers 2x, which removes the FF even-mode latch.
- `pt_vfloor` (`analog/timing/vfloor.spice`): a VCTRL floor, which removes acquisition stalls.

Plan and scope: [v11-plan.md](v11-plan.md).

## Evidence

| Topic | Location |
|---|---|
| Ring design, simulations, layout ECO and tools | `scratch/v11/ring/README.md` (`eco/`, `tools/swap.py`, `tools/chipswap.py`) |
| Floor sizing and rf 640 ns runs | `scratch/v11/floor/` |
| rf checks | `scratch/v11/rf/` |
| Peer replays | `scratch/v11/peer/` |
| Wired K1-K11 | `scratch/v11/k-wired/` (the split block GDS are not committed; rerun to regenerate them) |
| Reviewed ECO manifest | `integration/signoff/eco/wired-six-a-v11.sha256` |
| Release notes | `integration/release/notes-{wired,rf}.md` |
| Published errata | `scratch/v11/release/ERRATA-{wired,rf}.md` |

## Reproduce a release
1. Start from the v9 routed run (`v9-wired-six-a`).
2. Apply `scratch/v11/ring/tools/chipswap.py` with `eco/pll_ring_kx2_vf.gds`.
3. Run signoff.
4. Run `integration/release/release.sh` with `RELEASE_VERSION=v11`, then `verify_release.py` against v9.
5. Use the tool images listed in `scratch/v11/ring/README.md`.

## Open items (v12 starting points)
- **LOCK output:** not sustained at any corner. Firmware must not gate on it; measure frequency on CLK_OBS instead.
- **TIM-04 (rf):** 640 MHz /16 is not reached within 640 ns (TT 693 MHz, SS 606 MHz). Bring-up trains on the TX ring. B's 960 ns and warm-restart runs had not finished when this was written; add their results to the errata when they finish.
- **WRX-23 (wired):** ring start is fixed in simulation; it stays open until confirmed on silicon.
- **VCTRL:** still dips to about 0.69 V during acquisition, below the floor's DC level, but the ring keeps running.
- Unchanged from v9: B53/B46 (USB_DP/DN back-feed), the PAD-19 `pad_tlp` exception, and the v12 backlog in v11-plan.md.
