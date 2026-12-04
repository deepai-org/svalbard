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
