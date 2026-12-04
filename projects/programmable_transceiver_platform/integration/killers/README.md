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
