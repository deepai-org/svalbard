# `pt_pll_vreg2`: supply regulator of the two ring PLLs

One cell regulates the supplies of `pll_tx` (`pt_pll_ring_core`) and `pll_cdr` (`pt_pll_ring`). It exists because
the rings convert supply ripple into deterministic jitter; the requirement is at least 20 dB of supply rejection
over 10-200 MHz and less than 5 ps peak of supply-borne ring jitter (risk PDN-04).

## Interface

Ports (`generated/pt_pll_vreg2_layout.spice`): `VIN VOUT_TX VOUT_CDR VSS BYP_TX BYP_CDR ATB_OUT ATB_G`

| Pin | Chip-top net (`integration/chips/{rf,wired}/chip.conn`, instance `pll_vreg2`, pll island) | Notes |
| --- | --- | --- |
| `VIN` | `RAIL_pll` | switched pll island rail |
| `VOUT_TX` | `VREG_TX` -> `pll_tx.VDD` | the output inside the OTA loop |
| `VOUT_CDR` | `VREG_CDR` -> `pll_cdr.VDD` | follows the same gate, open loop |
| `BYP_TX`, `BYP_CDR` | `c_pllvreg_byp_tx`, `c_pllvreg_byp_cdr` (`pllvreg.config.tx_bypass`, `rx_bypass`) | 1 shorts that output to `VIN`. **Reset value 1**; software clears it before use. Bypass is a fallback, not an operating mode (`spec/power-delivery.md` section 5.3) |
| `ATB_OUT`, `ATB_G` | not bound to a test-bus leaf | `VOUT_TX` and the pass gate through 20 k; forcing `ATB_G` sets both outputs externally |

## Circuit

* Shared: divider (30 k / 270 k, output = 0.9 x `VIN`), slow OTA, 30,000 um2 MOS gate capacitor.
* Per output: one pass macro `pt_vreg_pass` (native `nfet_06v0_nvt` source follower, 60 fingers of
  W 100 um / L 2.7 um), a 3,000 um2 MOS output capacitor and a W 1000 um bypass PMOS.
* The output impedance is 1/gm of the follower, so the ring's current steps do not move the output and the PLL
  sees no extra pole. The output tracks 0.9 x `VIN` at low frequency.

## Published layout (r2, TIM-38)

| Item | Value | Source |
| --- | --- | --- |
| Top cell | `generated/pt_pll_vreg2.gds` (sha256 5a6cd14d...) | |
| Outline | 480.4 x 504.2 um (bbox -62.5..417.92 x 0.9..505.05) = 0.242 mm2 for both rings (r1: 445.4 x 389.4) | `generated/pt_pll_vreg2-layout.json` |
| Pins | all Metal4 on the top edge (y 504.8): BYP_TX -62.2, BYP_CDR -61.2, ATB_OUT -60.2, ATB_G -59.2, VSS -52.0, VOUT_TX -39.0, VOUT_CDR -26.0, VIN -13.0; VIN / VOUT_* / VSS on 12 um tracks | GDS labels |
| Pass macro | `generated/pt_vreg_pass/`, 199.1 x 102.9 um: 20 alternating S/D Metal2+Metal3 bars, Metal4 S/D plates, 85 um edge pins, gates contacted at both ends; Magic DRC 0, LVS unique | `pll_vreg2_pass.py` |
| Magic DRC / LVS | 0 / unique, also on the exported GDS after the NAT fix | `pt_pll_vreg2-layout.json`, `-lvs.txt` |
| KLayout precheck (GDS read back) | main 0 / antenna 0 | `pt_pll_vreg2-kldrc.json` |
| Extraction | `generated/pt_pll_vreg2.ext.spice` (Magic, C only); R+C by `scratch/reviews/rc_audit/rcx.py` (qualified recipe) | `evidence/pll_vreg2-r2-tones.json` |

r2 against r1: the output path that r1 ran through single Via2/Via3 cuts and 0.4 um pins (VOUT_CDR port to pass
source 26 ohm) is now 3.85 ohm median (VIN to pass drains 2.92 ohm), pass macros in the top row next to the pins.
The caps are r1's (VG 30,000 um2, 3,000 um2 per output).

## Verified numbers (r2)

Full R+C extraction of the published GDS (qualified recipe: extresist threshold / mindelay / minresist 0, fixcap C
repair, per-net ground C error 0.0, KLU), extracted `pt_pll_ring` on `VOUT_CDR`, the other output loaded with 7 mA,
tt/27, VIN 3.25 V; real ripple tones on VIN (`pll_vreg2_ext.py tones:tt:<mV78>:<mV156>`):

| Tones on VIN | Ring DJ (sum of tone peaks) | Limit |
| --- | --- | --- |
| 37 mV @ 78.125 MHz + 77 mV @ 156.25 MHz (published GDS) | 7.96 ps (3.26 + 4.71); supply rejection 20.4 / 18.7 dB | < 5 ps: **fail (v1 erratum, TIM-38)** |
| 46 / 37 mV (same layout, earlier build) | 6.25 ps | fail |
| 39 / 46 mV (same layout, earlier build) | 6.18 ps | fail |

Ideal capacitors added to the same netlist (37 / 77 mV tones): +140 pF VG and +56 pF VOUT 4.70 ps; double that
3.27 ps; VG alone 5.87 ps; VOUT alone 6.32 ps. The extra capacitance (about 0.09 mm2 of MOS cap) does not fit next to
the cell on `pt_rf`, so v1 ships r2 without it and the gap is an erratum.

Not rerun on r2 (r1 numbers no longer apply): DC / dropout, the 10-200 MHz PSRR sweep, start-up, bypass drop, ss / ff.
## Flow

```
python3 analog/pll_vreg/pll_vreg2_pass.py     # pass macro
python3 analog/pll_vreg/pll_vreg2_layout.py   # top cell, DRC, LVS, GDS, records in generated/
python3 analog/pll_vreg/pll_vreg2_ext.py      # extracted benches -> evidence/pll_vreg2-ext-*.json
```

`pll_vreg.py` holds the shared benches and the single-output schematic generator.

## Single-output cell `pt_pll_vreg`

`generated/pt_pll_vreg.gds` (ports `VIN VOUT VSS BYP ATB_OUT ATB_G`, 398.0 x 605.6 um = 0.241 mm2, Magic DRC 0,
LVS unique, precheck clean; evidence `evidence/pll_vreg-ext-packed.json`) is the one-ring version of the same
circuit. It is not instantiated at chip top.

## Open items

Risks: `spec/risk-register.md` PDN-04, LO-02.

* The ring-load runs used the ring extraction current when the evidence was written; the published ring has
  been revised since (`../timing/README.md`, `pt_pll_ring`). Not rerun.
* Ring-to-ring coupling through the shared pass gate (both extracted rings on one cell) is not simulated.
* No runs at a trimmed `VIN` of 3.50 V, at sf / fs, or with resistance-aware extraction of the output path.
* Rejection below about 1 MHz is small (8-11 dB at 100 kHz); the loop bandwidth of the ring PLL is relied on
  there, without a simulation of the two together.
* `ATB_OUT` / `ATB_G` are unbound at chip top; the enable terms `vreg_tx_ok` / `vreg_rx_ok` of the rings
  (`integration/chips/ctl_ports.txt`) have no source in this cell.
* This cell does not meet the QVCO rail requirement; the QVCO needs its own regulator
  (`../timing/README.md` "LO integration" LO.3).
* `pll_vreg.py` has an uncommitted one-line bench edit (ring port list).
