# pt_pll_vreg2 r1 (kept for pt_rf)

pt_rf keeps r1 by coordinator-A's decision; pt_wired uses r2 (`pt_pll_vreg2.gds`). These files are r1 exactly as
published (fb7745da / d617d39d), renamed only: `pt_pll_vreg2_r1.gds` sha256 b2af4c26... since the INT-37 LVPWELL step (2026-12-01; was 38ecd5e2), equal to the sha in
`pt_pll_vreg2_r1-kldrc.json` (main 0, antenna 0) and `pt_pll_vreg2_r1-lvs-kl.json` (KLayout read-back LVS match against
`pt_pll_vreg2_r1-lvs-reference.spice`, the layout netlist plus the 2 antenna diodes). The top cell inside is still named `pt_pll_vreg2`, ports
`VIN VOUT_TX VOUT_CDR VSS BYP_TX BYP_CDR ATB_OUT ATB_G`; outline 445.4 x 389.4 um (bbox -27.5..417.92 x 0.9..390.25),
pins Metal4 on the top edge (y 390.0): VIN -6.0, VOUT_CDR -11.0, VOUT_TX -16.0, VSS -21.0, ATB_G -24.2, ATB_OUT -25.2,
BYP_CDR -26.2, BYP_TX -27.2.

Known defects (risk register TIM-38, INT-37): output path 26 ohm (r2 fixes it); the 2 n+ antenna diodes now sit in LVPWELL
(INT-37 fixed 2026-12-01: diode_lvpwell_check PASS, extracted by the KLayout deck).
