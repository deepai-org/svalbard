# v11 contingency review

Run from this directory with an intact release root containing pt_rf/v9
and pt_wired/v9, the two original annotated v9 tags, and v10-supplement
commit 8302a47d7dbbc81ecacc52209e1958c75d67727b available locally.

```sh
python3 -B review_v11.py /path/to/scratch/release --render
python3 -B test_v11.py /path/to/scratch/release
```

The preview checks the 20 recorded bundle files against the v10 snapshot,
including the filled GDS, precheck and signoff artifacts. It also checks
the current register against the original v9 errata. The negative tests
edit temporary copies and in-memory tables only. No release is modified.
The v10 review remains reproducible at its own tag.

Review scope.md against both owners' results before freezing SUPPLEMENT.md.
Run without --render to compare the frozen supplement to a fresh render.
The comparison includes the new notes and linked references. Neither
script reruns physical verification, authenticates tags cryptographically
or replaces verify_release.py against each chip's v8 baseline.

The evidence index covers the tracked files under scratch/v11 outside
this fallback directory. Reproduce it from scratch/v11 in a clean
checkout with the following command. The index binds the committed file
list to the working file contents, including archived waveform samples.

```sh
set -eo pipefail
git ls-files -z -- . ':(exclude)fallback' | xargs -0 sha256sum | sha256sum
```

## Electrical diagnostic replay

From this directory run `bash replay.sh /path/to/scratch/release` with
Python, NumPy, Icarus Verilog and the full repository checkout. The
script rebuilds test inputs, reruns SPI and reset tests, checks archived
measurements, compares the wired ring traces and runs the supplement
negative controls. It does not run new SPICE transients. A successful
exit means the observed results reproduce, including failed gates.
The R5 check replays both signed sidebands and mute with decoder controls.

## Signed layout readback

Run `bash verify_bundles.sh /path/to/scratch/release /path/to/new-log-dir`
on a machine with the original source runs, routed DEFs and pinned
Docker image. Choose a fresh directory on a volume with at least
30 GiB free. This runs verify_release.py separately for each v9 chip
against its v8 baseline. It reads the release mounts read-only, caps
Docker memory at 4 GiB and uses the verifier's one-CPU limit. The logs
wired.log and rf.log record the two original absolute release paths.
The READY lines apply to the archived bundles only. Check the errata
and the electrical evidence before deciding whether to enable payload.
