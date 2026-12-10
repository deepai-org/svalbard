# v6 shuttle errata supplement

Two compound identifiers were omitted when the v6 ERRATA.md assets were generated from the tagged risk register. Supply this supplement alongside a retained v6 release. Both entries were open at release.

| Open item | Applies to | Consequence and disposition |
| --- | --- | --- |
| VER-KL1 | pt_wired-v6 and pt_rf-v6 | Concurrent prechecks for the same block can share a work directory and attribute a result to the wrong GDS. Use a separate work directory for each run, serialize checks for the same block name, verify the hash of the GDS read by the deck, and check for unplaced antenna-diode requests. |
| RXR-ESD-1 | pt_rf-v6 | The earlier 2 kV HBM-like simulation of the LNA input relied on the transient oxide limit. A subsequent 1 kV compact-model screen of the released LNA with the r4 physical pad and high-resistance ring covered ten pin/polarity cases at tt, 27 °C. Peak LNA gate stress reached 4.254 V on a 3.3 V device (5.0 V transient limit). Other corners and silicon qualification remain open. See the [screen record](../rx-esd/v6-high-r.json). |

| Release | SHA-256 of filled GDS |
| --- | --- |
| pt_wired-v6 | `b13ff463f85116a8764c01b779f18aaf86d5324d3b01b00130d67c7995a4d2b9` |
| pt_rf-v6 | `a908d2656347c5a0a501b1ceca4044a1fc52ba65ebcb20a629a02f7edd874209` |

**Wired bring-up clarification.** The mandatory TIM-40 bypass ordering in the original wired summary applies to r1/r2 regulators. Both v6 chips ship the r3 regulator with independent feedback loops. The wired release may keep the earlier sequence as a precaution. [Regulator measurements](../../v6/vreg2/REPORT.md)

Source records are the VER-KL1 and RXR-ESD-1 rows in `projects/programmable_transceiver_platform/spec/risk-register.md` at the corresponding release tag.

For RF sensitivity bring-up, B5 specifies the external fallback LNA with on-chip LNA bypass. B18 specifies the input matching network and B25 its trimmer tuning procedure.
