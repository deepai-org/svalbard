# v6 shuttle errata supplement

Two compound identifiers were omitted when the v6 ERRATA.md assets were generated from the tagged risk register. Supply this supplement alongside a retained v6 release. Both entries were open at release.

| Open item | Applies to | Consequence and disposition |
| --- | --- | --- |
| VER-KL1 | pt_wired-v6 and pt_rf-v6 | Concurrent prechecks for the same block can share a work directory and attribute a result to the wrong GDS. Use a separate work directory for each run, serialize checks for the same block name, verify the hash of the GDS read by the deck, and check for unplaced antenna-diode requests. |
| RXR-ESD-1 | pt_rf-v6 | The earlier 2 kV HBM-like simulation of the LNA input relied on the transient oxide limit. Device exposure at the 1 kV target remains unverified with the released LNA and r4 RF pad. A repeat screen needs the assembled rail connections and per-device terminal stresses. |

| Release | SHA-256 of filled GDS |
| --- | --- |
| pt_wired-v6 | `b13ff463f85116a8764c01b779f18aaf86d5324d3b01b00130d67c7995a4d2b9` |
| pt_rf-v6 | `a908d2656347c5a0a501b1ceca4044a1fc52ba65ebcb20a629a02f7edd874209` |

Source records are the VER-KL1 and RXR-ESD-1 rows in `projects/programmable_transceiver_platform/spec/risk-register.md` at the corresponding release tag.
