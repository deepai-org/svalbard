# Fallback review

Run `python3 -B review.py /path/to/scratch/release` with both annotated
tags available. The release root must contain pt_wired/v9 and pt_rf/v9.
Run with `--render` to inspect changes before updating SUPPLEMENT.md.

The check reads each GDS and compares its SHA-256 against the annotated
tag, a pinned digest and the bundle checksum. It checks the bytes of the
listed reports against the snapshot and regenerates the current register
rows to identify amended, new and absent errata. It leaves the original
release files untouched. It does not verify a cryptographic tag signature
or rerun physical checks. Run integration/release/verify_release.py
separately against the v8 baseline for release readiness.
