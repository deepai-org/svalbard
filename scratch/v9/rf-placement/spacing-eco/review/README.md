# RF spacing repair checks

Run `python3 check.py` here to verify selected results against the reviewed
DEF and stream hashes. Recreate the boot reports with
`scratch/v9/cross-verification/check_bootpath.py rf RUN RCX RCX/bootpath`.
Use `--tt-only` for the early typical-corner result. This regenerates the
decks, checks solver settings and reads the time traces in staging.

The raw stream 32951a5c has 1,270 density markers. The filled preview
4e5d57b3 has zero. Removing 799 fill instances or shapes from one 500 µm
square produced three DCF.1a markers. The release stream still requires
separate verification.

Both streams contain the 20,756 distinct cuts expected from the 813 fixed
routes. Relative to rejected d1209c1b the via counts changed on HOST_CLK,
WIRE_CK and VREF_CONV. The dropped-cut control detected one missing HOST_CLK
cut. All 27 protected nets stayed at or below their v8 resistance, Metal1
length and single-cut counts. The four LO signal vertex counts and six
ground contacts agree before and after fill.

Raw LVS remains false under INT-41. All eleven finding records match signed
v8 exactly. The independent short gate found zero new violations and the
black-box check passed on 9,730 pins across 210 instances. K11 used the pad
list and PDK models and detected all three seeded faults. Its input manifest
records the preview stream for provenance. The model check cannot establish
physical connectivity. Full sign-off and independent review remain required.

All nine boot decks completed. The measured digital POR delays after VDD
reached 90% were 41.17 ms typical, 46.18 ms slow and 35.11 ms fast. SPI
preserved 32 clock edges and 16 MISO edges per deck with and without
aggressors at each corner. The early typical-corner results match the
corresponding rows of the three-corner replay.

K1 bound 263 instances and verified 468 pins across 62 provider pads. Three
characterization structures have no extracted pins. The disconnected control
pin, unbound pad and single-pin defect each produced the expected finding.
Device presence passed for 195 blocks. No cross-instance well merges were
reported. The pad supply ties passed the seeded island-rail test.

Run `python3 check_floating.py K5_DIRECTORY` after the floating-gate extraction
completes. The runner exit status covers the two injected defects. This
additional check also inspects the positive top and block results and
requires the Magic cross-check for any disputed KLayout gate finding.

The raw RF layout smoke run toggled all 127 control ports across 314
consumer pins. The field walk matched signed v8, including the rejected
`rfpll.config.band_min=15` write. Both the positive and seeded-cut
netlists matched the release runner's independent extractions byte for
byte. The cut test caught all eight expected fault types. K9 also caught
the four seeded output-enable, polarity, bypass-pull and power-switch
defects. These digital checks do not qualify RF analog operation.

The width audit covers 26,679 segments across 813 fixed nets. The raw and
preview reports match byte for byte. No drawn area was missing. Distinguish
the 23 fixed protected nets from the wider freeze set. All 23 have zero
Metal1 length and only 1×2 or 2×2 via arrays. Of the other 790 fixed nets,
331 use Metal1. RAIL_rf_tx uses 64.84 µm of Metal2, an exception to the
planned Metal3–5 restriction. Keep this exception visible at review.

The remaining four protected paths are existing straps. A 0.5 µm mesh
on streamed metal gives 7.3321 Ω for RF_TX_N, 3.6111 Ω for RF_TX_P,
15.0548 Ω for VREG_CDR and 6.6511 Ω for VREG_TX. Each matches its v8
mesh result. These values use a different resistance model from the
DEF path comparison in strict.json.

The independent XML recount found zero raw antenna markers and matched
the three density counts above. The reader rejected the earlier layout's
585 main-deck findings under a zero-marker criterion. Pairing the current
antenna database with the filled preview hash also failed as expected.
The release runner passed both smoke tests and reproduced all five K9
reports exactly. The main deck and shuttle precheck remain separate gates.

The filled release candidate 93f0647b and preview 4e5d57b3 have the same
canonical hash across 2,506 cells. To repeat that comparison with both
streams, use scratch/v9/cross-verification/fill_equivalence.py. The archive
replays the recorded comparison and release measurements. The six shield
connections and LO vertices match the raw layout. Both sets of LO routes
have zero measured length mismatch. The nearest clearance is 229.645 µm.
The TX mixer and summer geometries match their characterization layouts.
All 1,656 diodes are covered in each stream. Removing one well box exposes
one diode in each control. K10 found no shorts or intrusions across 738,220 dummy shapes.
It detected all three seeded faults. The filled preview antenna XML
also contains zero markers.

Run `python3 check_supply.py` here for the five archived K2 reports on
32951a5c. The break and short controls were detected. All 33 loaded joints
match the earlier extraction and pass. The highest modeled joint drop
is 5.96 mV at bbfilter_i.VSS against 10 mV. Hook wire resistance is
excluded. The single-cut control gives one overload at rx_ref_in.VDD.
Of 497 records, 495 are unchanged including 166 unlocated entries that
require separate terminal checks. The two changed records are unloaded
VSS hooks HK195 and HK206, both edited in the ECO. Their measured overlaps
increase from 0.11 µm² to 0.12 and 0.13 µm² respectively.

Run `python3 check_terminals.py` to parse the archived DEF and verify all
2,266 fixed terminals against raw, preview and release probes. Each stream
has 450 distinct DC groups. The check includes the shared supply hooks
and winding groups. It rejects a missing terminal, a terminal on two
clusters, an open and a merged clock pair on each stream. The extraction
checkpoints bind the first 800 nets to each GDS and the extraction script.
The completed reports cover 813 nets.

Run `python3 check_domains.py` to reconcile 173 K2 warnings against the raw
and release probes, layout netlist and provider bindings. The checks cover
367 supply groups, 166 provider pins and seven diode taps. Each replay
also rejects six faults. Three routed hooks outside the fixed set use
the raw layout netlist in this audit.

Run `python3 check_hooks.py` to check the three remaining hooks on the
filled release GDS. The probe coordinates come from the DEF placements
and LEF pin rectangles. Both endpoints of HK50 and HK54 join VDD and
both endpoints of HK249 join VSS. The reference hooks HK51 and HK248
match the full extraction. Three deliberate pin swaps are detected.
This brings direct release coverage to all 370 supply groups.

Run `python3 check_main.py` to compare the raw stream with the rejected layout. All three reports cover the same 737 main-deck categories. The raw stream 32951a5c and the filled preview 4e5d57b3 each have zero markers. The rejected stream d1209c1b has 585 markers on nine rules and must fail the zero-marker check.

### Raw sign-off and grid self-test

Run `python3 check_signoff.py` and optionally supply the raw run's `signoff/signoff.json` to check byte identity. The full RF sign-off at 9bc1da8b had 14 passing checks and one informational unfilled density report. All 39 Boolean gates passed. Filled-layout main DRC and shuttle precheck are separate.

The original self-test omitted pads.json when copying the run. The clean copy then failed the grid check. The revised fixture includes the pad boxes used by the RF_TX_P and RF_TX_N routed straps. The unchanged copy now passes. Deleting just the pad file reproduces two unfed entries and fails only grid connectivity. The archived before and after logs retain the original fault cases and this extra control. The collector, grid checks, layout and original sign-off report were unchanged.

### TX rail crossing

Run `python3 check_rail.py` to check the archived crossing coordinates and reject each missing layer. To reproduce the record with KLayout Python, supply the filled GDS and final routed DEF as positional arguments. The two 1 µm wide Metal2 segments are 33.36 and 31.48 µm long. At x = 919 µm the vertical segment passes under LO_IN and LO_IP on Metal3, TXLO_IP on Metal4 and BBI_TX_N on Metal5. The check verifies the full width of both Metal2 segments and the intersecting rectangles of those four signals in pt_top_wiring. A direct layer change would short another net on each proposed layer. The check does not rule out a different path.

### K5 floating inputs

Run `python3 check_k5.py`. The raw GDS binds 263 instances. All 77 blocks completed, covering 806,199 MOS devices. KLayout flagged one net in por and five in pt_lna. Magic found none in those blocks with the same device counts. Neither block meets the K5 criterion for a confirmed floating gate. Both the iso_pd fault and the top-level enable cut were detected.

The top-level control removes entire shapes touching a box across multiple layers. Comparing groups of named pins by cell and transform shows changes to five groups, including the intended c_aosc_en. This broad control alone cannot demonstrate detection of an isolated open.

Run `python3 check_single.py` for an isolated open. The additional control uses `killers/k5/single.py` with the pinned k5_top.py, raw GDS and output JSON as arguments in the KLayout image. It removes exactly one Metal3 path from pt_top_wiring at (2321, 3121.44) µm in memory. The reference judge reports only c_aosc_en split into two pieces, with aosc.EN and digital.c_aosc_en as singletons. Grouping the named pins independently of net IDs confirms no other named group changed.

The filled-preview postcheck initially lacked extraction.sha256. Both the extracted pin map and its checkpoint matched the archived 9a220823 inputs byte for byte. The restored manifest uses those archived hashes. The resumed terminal and width checks agreed with the raw results, including all 2,266 terminals and all 813 fixed nets. The shuttle check runs on the filled release candidate separately.

### RF pad and shuttle-interface preflight

Run `python3 check_pads.py` to verify the K3 and K6 records for the raw stream and the exact filled stream supplied to precheck. This is separate from the official shuttle precheck. K3 covered 74 bond sites, 70 pad instances and 557 pins. It detected all four faults. The named board ties match the four extra VDD contacts and seven extra VSS contacts in the RF notes. A swapped contact is rejected. No host FPGA constraints were checked. The reference input uses the supply pads for clamping.

K6 passed all eight checks and six negative controls on each stream. Its results agree apart from the number of layer-purpose pairs containing geometry. To repeat the independent shape count, run `killers/pads/layers.py` with raw and filled GDS paths under KLayout Python. The seven added pairs account for 738,220 dummy shapes. Three existing marker layers also gained shapes, corresponding to NDMY, IND_MK and PMNDMY. Counts do not establish geometric identity.
