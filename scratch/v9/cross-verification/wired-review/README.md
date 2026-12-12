# Wired candidate cross-verification

The independent read-only verifier reported READY against signed v8 for the private v9 bundle with GDS 67dd90ed, source.txt cd7f1f61 and ERRATA.md 337e91a5. The signal and supply layout identifiers are in binding.json. The notes check compared the six reported resistance pairs to the independent full-precision route measurements rounded to one decimal place. Two altered resistance values and an obsolete layout identifier were rejected.

The five compressed report databases contain zero items. The full raw LVS comparison remains false under INT-41. All fields other than elapsed times match the signed v8 report. All 1,183 nets and 295 instances were bound. The six internal and two supply alias findings agree with v8. Strict connectivity and black-box checks pass. Reproduce with wired_physical_read.py followed by the private bundle and v8 paths.

This review binds the stated snapshot only. source.txt still lists ad4d3ed1 for notes while the owner revised them after precheck. The owner was asked to refresh provenance and include the CDR startup discrepancy. Rerun verification after changes. This technical gate does not establish CDR startup or clear the outstanding analog errata.

## Reverification after the owner updated the notes

The main/ subdirectory records the subsequent release check against main commit 92bda7a6. The owner regenerated the package with source.txt b1a61836 and ERRATA.md a881535d. The notes match an independently generated copy byte for byte. All 134 risk rows and the six resistance pairs passed the notes audit. The verifier again returned READY on 67dd90ed. The independent XML and LVS results are identical to the earlier snapshot. The owner is holding submission for the CDR startup review.

## Wired eye correction in the secondary staging copy

The eye/ reports cover the separate private staging copy under
`scratch/release/.wired-secondary-67dd90ed/pt_wired/v9`. The owner's
original bundle was left intact. The regenerated ERRATA.md records the
48.5 mV / 0.219 UI far-end eye miss, with notes and register from 9bc1da8b.
It differs from the 1eeb4759 preview only in its source commit identifier.
The owner and secondary manifests show only ERRATA.md and source.txt changed.
The secondary copy also includes LEDGER.md and route_regress.json. The
release verifier returned READY against signed v8. The archived CDR control
in 97dc1cad did not start either. CDR startup and TX eye remain open.
The coordinator still needs to select the release bundle.

Run `python3 eye/check.py` to inspect the archived differences. Pass the
full staging bundle directory as an argument to check every file hash.

The `loop` directory records the secondary bundle refreshed at fda04eb4
after the retimed wired loop diagnostic missed its zero-error gate.
Run `python3 eye/check.py --loop` with an optional path to the complete
v9 bundle. The GDS and physical reports match the earlier review. The
errata identify both the TX eye miss and the behavioural sampler failure.
The release verifier checks packaging and regressions. Its READY result
does not qualify wired first light.
