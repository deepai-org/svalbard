# V9 ring model and bulk audit

Both chip manifests use pt_pll_ring for pll_cdr. The four stream comparisons cover the unfilled and private filled candidates. Across 26 populated geometry layers the cell has zero XOR area versus c5bf0dfa. The superseded cb629576 control differs on six layers including COMP and Poly2. The test checks cell geometry and the instance transform. It does not measure top-level coupling.

The published pll_ring.ext.spice (512031ac) still includes the stage-0 NMOS clamp. The standard K8 SPICE portion therefore counted one extra device per chip. The GDS tap checks use the actual candidate files. check_ring_bulk.py replays the SPICE scan with only that master replaced in memory. Fresh C-only extraction of the old GDS reproduces the published scan. The v9 extraction removes the XRING/N1 to VSS device gated by XRING/P1. Both 53-block scans remain clean with 43,835 MOS on RF and 21,991 on wired. An injected floating bulk in the new ring is detected on each chip.

Magic reports 3,640 missing-node capacitor warnings per GDS, all under dcf_taps. Node names and multiplicities match across versions although the endpoint order differs. Both outputs contain 4,610 capacitor records. Treat the C-only model as a simulation approximation. The CDR calibration bench aliases the filter node at the 20 µm resistor from ATB_VCTRL to its previous name so both sides receive the same initial voltage.

Run extract.sh from this directory on the shared host. Run check_ring_bulk.py with the programmable_transceiver_platform project directory as its argument. The original xor.sh runs in the rf813-ground-link/wired-review/cdr staging directory, with chip files and manifests mounted read-only.
