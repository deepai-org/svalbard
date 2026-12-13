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

The source inventory identifies the pre-fill run GDS used by signoff.json
and the precheck version and PDK. The precheck summary must name the
filled GDS digest, complete the 17 expected steps, and report zero on
all five error metrics. The supplement also pins the OAS, bring-up
procedure and both updated note files. The raw stream digest comes
from the recorded inventory. Only the final release stream is rehashed
from GDS bytes by this script.

Run `python3 -B negative.py /path/to/scratch/release` to inject six
faults per chip into temporary metadata copies. The controls include
substitution of the final GDS hash for the earlier sign-off input.

The [wired](verify-wired.log) and [RF](verify-rf.log) verification logs
record the strict checks for the two unchanged layouts. Paths in these
logs are relative to the local release root. From the project directory,
set D to that root and run the following commands with Docker available.

```sh
python3 -B integration/release/verify_release.py "$D/pt_wired/v9" --baseline "$D/pt_wired/v8"
python3 -B integration/release/verify_release.py "$D/pt_rf/v9" --baseline "$D/pt_rf/v8"
```

The verifier checked the existing precheck reports and read each final
stream in Docker. The verification run limited Docker to 4 GiB of memory.
The layout smoke test uses the earlier stream identified in the source
inventory. The release verdict coexists with open electrical errata.
