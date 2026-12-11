# Chip-killer checks (v3, spec/v3-plan.md)

## K11 back-powering and power sequence: `k11_backpower.py`

`python3 k11_backpower.py [--pdk <gf180mcuD>] [--chip rf|wired|both]` (about 10 s, 1 thread; exit 1 on a P0 or a missed
negative control). Reads the bond maps, the shipped pad netlists (custom families: `analog/pads/generated/.../physical-r-typ.spice`;
provider sites: PDK `gf180mcu_fd_io.spice`), the provider-site cell names (`<run>/pads.json` io), `spec/board-requirements.md`
and `spec/bring-up.md`. Per driven pad: ngspice .op with the die supply floating (1 Mohm), with a 22 kohm core load, held at 0
(injection current), and for 5 V-capable drives (USB VBUS short 5.25 V, 5 V on provider pads) floating and held at 0 with
every MOSFET's gate stress checked against 3.63 V (03v3) / 6.6 V (06v0). A pad that lifts VDD >= 1.0 V (POR may not
re-issue reset) needs a board rule naming its net. Negative controls: seeded pad-to-rail diode on the supply-less
`pad_rftxpad`, seeded `nfet_03v3` gate on the `in_c` pad node, `USB_DP` removed from the board-rule text.
Result: `generated/k11_backpower.{json,txt}`.

## K6 shuttle format and cross-chip guard: `k6_shuttle.py` (wrapper `k6_run.sh`)

`k6_run.sh <rf|wired> <chip gds> [chip_smoke-summary.json] [out dir]` (tool image, 1 cpu, < 1 min; `PC=` precheck tree,
default `scratch/integration/signoff-run/pc182` = 1.8.2). Reads only the GDS, the precheck tree (its `check_size.py`
constants and forbidden list, `generate_id.py` ID-cell coordinates, golden `mask_1x1.gds`), the PDK layer maps and
`integration/macro/<chip>/` (gz GDS + `sha256.txt`). Checks: one top `pt_chip_top`; dbu, origin, 3932 x 5122 (1x1);
no Via5/MetalTop/ESD/FuseWindow geometry, GUARD_RING_MK present, every geometry layer known to the PDK; seal ring cell and
marker span the die; pad openings cover the golden pad mask (CheckMask: not a step of the 1.8.2 flow); the four ID cells
at the template coordinates; label-layer inventory (text-only unknown layers, e.g. vendor IO `58/0`, are info); the
chip's `pt_digital_macro` geometry signature equals this chip's macro GDS (sha `7a6ff91a` rf / `77f10d5f` wired) and not
the other's, own blocks present and the other chip's absent, chip_smoke summary = this chip, PASS, this macro's netlist
sha, no `chip_id` fault. Negative controls (in memory): renamed top, moved origin, Via5 box, one mask pad opening removed,
other chip's macro, foreign block instance: all must be caught. Results: `generated/k6-<chip>-v2-{filled,unfilled}.json`.

## K3 pad ring vs the board: `k3_padring.py` (wrappers `k3_padext.sh`, `k3_run.sh`)

`k3_padext.sh <chip gds> <ext dir>` (PDK KLayout LVS deck, extraction only, 1 cpu, ~5 min; `NEG_OXIDE=1` adds the seeded
`neg_oxide` cell) extracts every pad master (provider cells, custom `pad_*` families, `atb_pad`) out of the CHIP GDS. Then
`k3_run.sh <rf|wired> <unfilled gds> <filled gds|-> <ext dir> <chip_smoke layout dir|-> --neg --out <json>` (tool image,
1 cpu, < 30 s): (A) the 74 Pad openings, counter-clockwise from clk_pad, vs bond-map sites: side, pad master (supply
sites dvdd / dvss, provider cell by net, custom family from chip.conn / common.conn), and each two-leg custom pad's
PAD_P / PAD_N label joined (metal, else poly) to the opening of the bond map's _P / _N net; (B) bond map ==
`spec/package-channel-<chip>.json` (site, bond pad, contact) == the COB KiCad board (sha-pinned) finger -> 70-pin contact,
supply polarity of fixed fingers, contacts cited in board-requirements; (C) a rail clamp in every supply pad master;
(D) wedge bonding: only pad-cell Metal1-5 / Via / Pad shapes under every opening (unfilled and filled; xx/5 markers info);
(E) no `*_03v3` MOS D/G/S on a pad node (pad_oxide_check) in every extracted master; (F) every pad-instance pin bound
consistently in the chip_smoke GDS-extracted top netlist. Negative controls: P/N label swap, bond-map net swap, COMP box
in an opening, `neg_oxide` 03v3 on PAD. Results: `generated/k3-<chip>-v2.json`.

## K5 floating gates and undriven nets (`k5_floating.py`, with `k5_top.py`, `k5_blocks.py`)

`python3 k5_floating.py <run dir> <outdir> [--blocks-skip=cell,..]` (host python; docker tool image `svalbard/librelane-gf180-guarded:2026.11`, 2 CPUs per job).
Reads only `chip/pt_chip_top.gds` (the hash-matched unfilled GDS), `chip/manifest.json` (instance name <-> transform),
`lvs/pt_chip_top.ref.spice` (chip.conn intent) and `lef/` (pin directions for cells not split out, enable-pin location for the
seeded cut). Writes nothing into the run dir.
- top (`k5_top.py`): hierarchical Metal1-5/Via1-4 extraction of the GDS, every block cell black-boxed by its own labels, the
  provider ring opened one level. Fails on UNBOUND / UNKNOWN instances, PIN_OPEN, SPLIT, SINGLE (one-pin non-NC net),
  UNDRIVEN (every pin on the net is a block input) and FLOAT_INPUT (a block input port with no top-level connection, NC_ nets included).
  A pin is an input when the block scan finds its port reaching only MOS gates; provider pads / skipped cells use LEF DIRECTION INPUT.
- blocks (`k5_blocks.py`): every distinct top-level cell is written out of the chip GDS and extracted alone with the PDK KLayout
  deck (no full-chip flat extraction); MOS gate nets not reaching a source/drain, diode, BJT or port through resistors are FLOAT.
  A KLayout FLOAT is re-checked with Magic on the same bytes; FLOAT only if both agree, else listed as KLAYOUT_ONLY.
- negative controls (always run, exit 1 if missed): the top wiring at one chip.conn EN pin is erased in memory and must be
  reported; a floating-gate MOS seeded into the iso_pd netlist must be FLOAT.

## K2 supply continuity, shorts, islands and hook IR: `k2_supply.py`, `k2_hookir.py` (wrapper `k2_run.sh`)

`k2_run.sh <rf|wired> <run dir> <out dir> [all|irall|real|break|short|ir|onecut]` (tool image, 2 cpus, run dir read-only;
~9 min per pass on the unfilled chip GDS; exit 0 only if the real passes PASS and every seeded defect FAILs).
`k2_supply.py` extracts Metal1-5 + Via1-4 of `chip/pt_chip_top.gds` (Via4 under FuseTop excluded) and probes every pin at
its own GDS label (block top-cell label layers; LEF rect only as fallback); GDS instances are matched to their names by
transform. Only the intent comes from the run (`nets.json` pin -> net, `pads.json` dvdd/dvss sites). Checks: all dvdd Pad
openings on one net, all dvss on another; every hook pin (VDD__HKn / VSS__HKn) on the pad net; every end of every
supply-class net (RAIL_*, VREG_*, VDD_LO) on one net; custom pad supply pins on VDD/VSS (or their rail); every RAIL_* is
neither VDD nor VSS and is fed by an `isw_*` whose VISL is on it and VDD on pad VDD; no extracted net carries two supply
names. Seeded defects: `break` erases a 1.5-25 um annulus of the top-level wiring/grid around one hook pin (por.vdd3v3),
`short` draws an M1-M5 stack + Metal5 strap from a RAIL_ pin to a VDD hook pin. Not covered: provider-pad tie pins
(io_bidir_* IE/PU/... hooks, K9) and antenna-diode ends.
`k2_hookir.py` (PDN-13): extraction without the `pt_pdn` grid cell; for every hook pin and every `island_trunks.HEAVY` pin
(full table, no exemptions) counts the piece's joint to the grid (cuts, or same-layer overlap = plate/landing) and gates
I <= 5.6 mA per cut and joint drop (4.5 ohm/cut) <= 10 mV; a hook with no joint fails. Hook wire resistance is not included
(a lower bound). Seeded defect `onecut`: the heaviest plated pin reduced to one cut.

When the piece has no cuts or positive-area overlap, a shared same-layer boundary segment establishes continuity only. Its length is reported in shared_edge_um. It contributes zero current capacity, so an edge-only connection with positive design current fails. The cache distinguishes instance transforms. Run `python3 check_k2_joint.py` in the KLayout image for point, gap, edge, layer, capacity and drop controls. For v9 RF run `python3 check_k2_hk300.py RAW.gds FILLED.gds` for the HK300 edge and local gap and corner controls. This checks the wire endpoint and complements full supply connectivity and hook extraction.

Results on the v2 unfilled GDS (v2-rf-b1 0f908b3d, v2-wired-b1 242c744c): `generated/k2-<chip>-v2-{real,ir}.json`. Continuity,
shorts and islands PASS on both chips; break / short / onecut seeded defects caught on both. Hook IR FAIL: rf 13 pins, wired 6
(single-cut hooks over the cut cap; lo_txbuf VSS 59 mA and ctle VSS 16 mA raised as P0 candidates in pt_comm 2026-12-04).
