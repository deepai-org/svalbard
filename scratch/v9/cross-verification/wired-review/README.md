# Wired candidate cross-verification

The independent read-only verifier reported READY against signed v8 for the private v9 bundle with GDS 67dd90ed, source.txt cd7f1f61 and ERRATA.md 337e91a5. The signal and supply layout identifiers are in binding.json. The notes check compared the six reported resistance pairs to the independent full-precision route measurements rounded to one decimal place. Two altered resistance values and an obsolete layout identifier were rejected.

The five compressed report databases contain zero items. The full raw LVS comparison remains false under INT-41. All fields other than elapsed times match the signed v8 report. All 1,183 nets and 295 instances were bound. The six internal and two supply alias findings agree with v8. Strict connectivity and black-box checks pass. Reproduce with wired_physical_read.py followed by the private bundle and v8 paths.

This review binds the stated snapshot only. source.txt still lists ad4d3ed1 for notes while the owner revised them after precheck. The owner was asked to refresh provenance and include the CDR startup discrepancy. Rerun verification after changes. This technical gate does not establish CDR startup or clear the outstanding analog errata.
