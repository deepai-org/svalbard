# Private CDR rollback control

These records establish whether the CDR ring change can be isolated in both unfilled chips. They are not release candidates. Neither signed input nor current candidate is modified.

Run python3 fallback/trial.py from the shared wired-review/cdr staging directory with the two ring references and raw comparison reports. It refuses to overwrite existing trial files. The signed donor leaf and current leaf must each have exactly the same GDS element multiset as the corresponding standalone reference. Only the body of pt_pll_ring__ct_ring9 is exchanged. The script compares every byte before and after the body against the original, including the distinct TX cell. Run bash fallback/verify.sh to independently read the results in KLayout. The assembled pt_pll_ring has zero polygon XOR area versus the old reference across all 26 populated layers.

Restoring a release would also require restoring the CDR master sources, schematic and extraction references, regenerating assembly provenance, then repeating sign-off, fill, precheck and cross-verification. The TX cell pt_pll_ring_core is separate.
