# RF v11 supplemental checks

Run `python3 -B verify.py` to check the archived reports and recount the
flat ring body ties. The script checks report content and digests. Fresh
extraction and circuit simulation require the run directories and PDK.
Source revision b4a94f28 includes the tools in
`projects/programmable_transceiver_platform/integration/killers`.

The RF unfilled stream starts with SHA-256 ba5b247c and the filled release
with e13e3525. The wired release starts with bfc44723. The RF layout and
assembly were checked from /tmp/v11b/rf-stage1. See pair/endpoints.json
for the exact release source hashes, design inputs and waveform endpoints.

| Check | Evidence |
|---|---|
| K1 and K9 | All 263 RF instances bound and 468 provider pad pins verified. Three connectivity and four polarity or control defects rejected. |
| K2 | Supply continuity and 497 hook IR checks pass. Break, short and one-cut controls fail as expected. The DC hook check does not settle switched-rail transients under PDN-18. |
| K3 | Both streams agree with the pad and bonding checks. Four controls detected. |
| K4 | Native OpenRCX on both v11 routed designs, no sanitization. 36 positive cases, three controls and all 39 endpoints verified. The separate nine-case RF boot test used the v9 SPEFs, identical to the fresh v11 extraction except for DATE. PWR-13 still requires correct strap and sequencing. |
| K5 | 263 instances bound, 77 cells and 806203 MOS checked. No undriven inputs or confirmed floating gates. Magic found drivers for the KLayout-only POR and LNA candidates. Both seeded defects were caught. |
| K6 | Filled and unfilled shuttle checks with the release smoke summary, six defects caught per stream. |
| K7 | Retain the historical mitigations for INT-32 and INT-33 via K1/K9, INT-34 via K4/K9, INT-36 and PDN-12 via continuity, INT-37 via DRC and well checks, and INT-38 via power-up and supply checks. No new erratum closures. |
| K8 | 53 SPICE blocks, 72 layout cells and 4461 active NWELLs. Wrong-bulk and missing-tap controls detected. |
| K10 | No touches in 738220 dummies on the released stream. All three seeded violations detected. |
| K11 | No findings under the prescribed board power sequence. Diode, oxide and board controls detected. |

The K8 wrapper initially expected 43840 MOS records by adding four to
the v9 count. The detector counts matching SPICE lines per definition.
The new ring extraction uses 46 subcircuits where v9 used one, changing
the ring contribution from 783 to 469 and the design total from 43836
to 43522. The unmodified detector and both controls were rerun.
Independent flat Magic extraction in ../../peer/macro counts 371 NMOS
bodies on VSS and 415 PMOS bodies on VDD compared with 368 and 414
on v9. These checks do not establish clock lock or RF performance.
