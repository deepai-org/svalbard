# Chips in fabrication: wafer.space Run #3 (accepted 2026-12-17)

These GDS files were submitted and accepted for fabrication on wafer.space Run #3, the third shuttle.
Both come from the 2AMLogic fork (https://github.com/2AMLogic/gf180-svalbard). Each is our v11 release with one cell
changed, plus corner artwork.

| Chip | Fork release | Fabbed GDS sha256 | Unfilled GDS | Base | Only change vs v11 |
|---|---|---|---|---|---|
| pt_rf | [pt_rf-v12](https://github.com/2AMLogic/gf180-svalbard/releases/tag/pt_rf-v12) | `ba307cffe39b40f5cf56d7d08beb63613fa2596aac1815b7d46bee99e5340a73` | `841d0635…` | pt_rf-v11 (`e13e3525`) | `pt_bbfilter_{i,q}__pt_bbf_ctl` (CNV-09 loopback decode) |
| pt_wired | [pt_wired-v13](https://github.com/2AMLogic/gf180-svalbard/releases/tag/pt_wired-v13) | `083f6b1d5750c6a8b2ad59e4600f0d8f61e472e03ac793fd3faba081225db2a9` | `91ce0954…` | pt_wired-v11 (`bfc44723`) | `pt_slicer` and its 5 sub-cells (StrongARM load balancing) |

The GDS files are in the fork's release assets, not in git. Precheck 1.8.3 `--cob` passed 17/17 with 0 violations,
and `verify_release` reports READY (fork records). We independently re-ran a cell-level diff against our v11 GDS. It
confirms the changes in the table: the remaining differences are fill, corner art and the top cell; no cell was
removed; `pt_pll_ring` is identical.

## Source and files

- **Source.** The fork's build records name commits `00e1f11f` (rf) and `01223138` (wired). Those were local merge
  trees and are not on GitHub. The public equivalents are the release tags: `pt_rf-v12` → `7830c989`,
  `pt_wired-v13` → `ad042d5e`. Cell sources: `analog/rf_rx/generated/bbfilter_{i,q}.gds`,
  `scratch/v12/rf/build_and_certify_bbfilter_v12.py`, `analog/wired_rx/generated/slicer.gds`, `slicer_compact.py`.
- **Release records** (copied here): `integration/release/fab-run3/ERRATA-{rf-v12,wired-v13}.md`, `source-*.txt`.
- **Routed DEF** (`integration/release/fab-run3/pt_{rf,wired}-routed.def.gz`). Neither chip was re-routed, so these
  are our v11 routes.
  - rf: byte-identical to the fork's record (`7de6a920…`).
  - wired: our v11 route (`c26a9a5c…`). The fork's record names `b0fad6a0…`, which is not published. Their
    full-chip GDS diff shows `0 DBU` top-level routing difference from v11, so the geometry is the same; the byte
    difference is unexplained. Ask 2AMLogic for their file.

## Errata corrections to the fork's records

- **CNV-09 (rf) is partly fixed, not FIXED.** In the fork's as-routed run
  (`docs/reviews/evidence/v12_rf_verification/cnv09_only_as_routed_rail_r3.json`), the R3 DAC → filter → ADC loopback
  passes only at TT 27 °C nominal. At SS 3.15 V / 85 °C, every case fails conversion scoring, including the muted
  one, which points to supply or ADC headroom on the routed rail. Some max-load FF and TT cases fail on phase. The
  loopback is a bring-up self-test, not the signal path; v11 had no loopback at all. Use it on typical dies; on slow
  dies, use the separate TX and RX diagnostics (bring-up R3).
- **Wired v13 gains margin, not a nominal fix.** With `c_pll_cdr_band = 0`, both v11 and v13 pass 0/10,000 PRBS7
  errors at nominal. Under frequency-offset stress, v13 has 15/10,000 errors against 131/10,000 for v11, and a final
  frequency error of +97 ppm against +1,149 ppm.
- **CDR band (both chips).** Use `ring_c.config.band` = 0 (`c_pll_cdr_band = 0`; reset default is 1). In band 0,
  600.18 MHz sits at about 1.37–1.40 V VCTRL, more than 200 mV above the `pt_vfloor` knee. With the default band, the
  ring settles near 1.12 V and 552 MHz (−8 %), close to the floor. Source:
  `docs/reviews/evidence/v13_wired_verification/pll_ring_band0_and_vfloor_audit.json` in the fork.

Open items carried from v11 (LOCK not sustained, TIM-04, WRX-23, VCTRL dip): see [v11-status.md](v11-status.md).
