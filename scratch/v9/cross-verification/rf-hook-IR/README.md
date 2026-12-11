# RF hook connection cross-check

The check used unfilled GDS d1209c1b. Run `python3 audit_cache.py results negative` in this directory. The previous checker reported one missing joint. Of 497 entries, 493 remain identical and four are corrected. The 166 unlocated entries are unchanged. See ../rf-supply-review.md for separate supply terminal evidence.

The HK300 VSS hook has no assigned heavy load. Its 280 nm Metal4 abutment is a connection with no current credit. See ../rf-hk300.json for raw and filled geometry tests including a one-nanometre gap and a point contact.

Three switch pins previously inherited a measurement from a different placement sharing their cell and cluster ID. The corrected cache key includes the instance transform. Repeating extraction without any cache on all 33 heavy pins plus HK300 reproduced all 34 rows exactly.

| Pin | Previous source | Previous cuts | Corrected cuts | Load (mA) |
|---|---|---:|---:|---:|
| isw_pll.VDD | isw_debug.VDD | 532 | 324 | 30.7 |
| isw_rf_tx.VDD | isw_lod.VDD | 830 | 527 | 45.8 |
| isw_rf_tx_b.VDD | isw_lod.VDD | 830 | 442 | 45.8 |

All assigned loads pass the joint limits. Reducing rx_ref_in.VDD to one cut and removing its overlap gives exactly one overload. This calculation excludes hook wire resistance. The uncached instrumented script requires k2_joint.py and k2_supply.py from the integration/killers directory alongside it in the original extraction image. The input hash files record the original staging paths.

Run `python3 check_suite.py` here for the full rerun on the ground-link layout. It checks the five report digests, both physical fault seeds and the uncached comparison including the one-cut fault. The two continuity failures on the broken POR connection and ten findings on the rail short came from deliberate faults. The unmodified run has 173 warnings reconciled separately in ../rf-supply-review.md. The hashes in inputs.sha256 and k2-source.sha256 refer to staging. This replay checks archived reports and does not run extraction.
