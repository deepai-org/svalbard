# v11 ECO: `pt_vfloor` inside `pt_pll_ring` (keepers 2× + VCTRL floor)

**Output:** `pll_ring_kx2_vf.gds`, sha256 `3b2023c944c0af990e2bf8cd0b8e551b28d1a10ad54777e0e36ea1661bd6cc6f`, 1.9 MB, top `pt_pll_ring`.

**Built from:**
- **Base:** `../tools/swap.py` output, `pll_ring_kx2.gds`. This is the published `pll_ring.gds` with `pt_pll_ring__ct_ring9` replaced by KN=2 / KP=4.
- **Floor cell:** `scratch/timing/vfloor/stage/vfloor.gds`, staged from `analog/timing/vfloor.spice` by `timing_flow.build_layout('vfloor', publish='never')`. Standalone: Magic DRC 0, netgen unique match, KLayout 0.
- **Script:** `eco2.py`, run as `klayout -b -r eco2.py` in the guarded image `490e0fc7`.

## What the ECO does

**Placement:** `pt_pll_ring__pt_vfloor` at (40.0, 382.2) µm, R0.
- I chose it with `scan2.py`. At this position:
  - no floor shape on Metal1–Metal4 or any via comes within 0.3 µm of an existing shape;
  - no floor device-layer shape comes within 1.5 µm of an existing device-layer shape;
  - the macro's DCF taps are ignored in the check (24–30 tap shapes under the cell are removed, and the cell's own COMP replaces them);
  - Metal5 shapes touch only the same-net straps.
- **Supplies:** the floor cell's 2 µm Metal5 VDD strap (x 44–46) and VSS strap (x 47–49) sit exactly on the macro's straps. VDD and VSS join there.
- **Removed from the floor copy:**
  - the ENB and VCTRL Metal5 pin stubs and their Via4;
  - every 81/10 shape. Magic reads the 81/10 pin boxes as Metal5, which in r1 gave MT.1/MT.2a/MT.4 errors.
- **Subcells:** uniquified as `pt_pll_ring__vfloor__p_*`.

**VCTRL route (Metal4):**
- The floor's VCTRL Metal4 extends from x 50.0 to 60.31 at y 411.98–412.38.
- A Via4 at (59.87–60.13) lands on the ATB_VCTRL Metal5 track at x 59.78–60.22.

**ENB route (Metal4):**
- From the floor's ENB pad at y 393.62–394.02, a Metal4 track runs east to x 107.71.
- A Via4 at (107.27–107.53) lands on the ENB Metal5 track at x 107.18–107.62. That net is `XHF.ENB`, which drives the XCLV clamp gate.

**Outline:** the bbox is unchanged at (-11.92, -128.98; 208.85, 664.55). There are 47 cells, against 43 before.

**First attempt (r1) and why it was abandoned:**
- r1 placed the cell at (40, 465.5) with its Metal4 rails aligned to the macro's.
- It shorted the floor's VFG node to `XRING.VT`. An internal Metal4 via pad at local y 10.6–11.2 landed on the macro's VT Metal4 line at 476.2–476.6.
- The device-summary LVS could not see this. The flat-extraction connectivity check below found it.
- r2 above uses a fully clean placement instead.

## Verification (r2)

**Block DRC** (`_v11vf_block_drc.py`: `block_drc.py` with the canary image changed to the compat image; PC_ENV `pc`), `pll_ring-kx2-vf.drc.json`:

| cfg | main | antenna | magic |
|---|---|---|---|
| P | 0 | 0 | 0 |
| L | 0 | 0 | 0 |
| X1 | 0 | 0 | – |
| X2 | 0 | 0 | – |

**Read-back LVS** (`_v11vf_block_lvs.py`), `pll_ring-kx2-vf.lvs.json`:
- KLayout extracts 808 devices in both P and L.
- Against the kx2 record (`pll_ring.lvs.json`, 804 devices), the only differences are the four floor devices:

| Device | kx2 | ECO |
|---|---|---|
| nfet l = 1 µm | 12 devices, W 102.67 µm | 13 devices, W 110.67 µm |
| nfet l = 2 µm | 11 devices, W 40.5 µm | 13 devices, W 44.5 µm |
| pfet l = 14 µm | none | 1 device, W 1.0 µm |

- Magic reports "Top level cell failed pin matching", as it already does on the unchanged published macro (pre-existing).

**Connectivity** (`connectivity.txt`, `net_compare.txt`):
- Method: flat Magic extraction (`ext.tcl`, compat image) of the ECO GDS and of the kx2 base.
- Follower X714, nfet 8/1: d = VDD, s = ATB_VCTRL, b = VSS, g = VFG.
- PMOS bias X745, pfet 1/14:
  - g = `XHF.ENB`, which is the gate net of XCLV (nfet 1/0.28, ATB_VCTRL to VSS);
  - s and b = VDD;
  - d = VFG.
- Diodes X7 (VFG to mid) and X352 (mid to VSS): each diode-connected, b = VSS.
- VFG carries exactly 3 devices.
- Net comparison against the kx2 base:
  - 357 → 359 nets, adding VFG (4 terminals) and mid (3 terminals);
  - terminal changes: ATB_VCTRL +1, VDD +3, VSS +4, XHF.ENB +1;
  - no other net's terminal count changes, including `XRING.VT` and `XRING.VH`.

## Notes

- **Not done here:**
  - the chip-level swap into the wired/rf chip GDS;
  - updating `generated/pll_ring.*`, `pll_ring.spice` and the netlist with the XVF instance;
  - a re-extracted R+C deck of this macro for simulation.
- **Coupling:**
  - The ENB Metal4 track crosses under the Metal5 straps and lines at x 44–107, including ATB_VCTRL at x 60. That is one perpendicular crossing, about 0.4 × 0.44 µm.
  - The VCTRL stub is 10 µm of Metal4.
  - No parallel run is next to a PFD DN track (TIM-39). This was not quantified by extraction.
