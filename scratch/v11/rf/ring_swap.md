# Isolated RF CDR replacement

Use the exact v9 unfilled chip stream and its published macro as the
first two inputs. Inside the pinned KLayout Python image, with sources
mounted read-only and an empty staging directory, run

```sh
python3 ring_swap.py /chip/pt_chip_top.gds /g/pll_ring.gds /new/pll_ring.gds /stage/pt_chip_top.gds
```

For a smoke test use /g/pll_ring.gds as input three too and append
`--identity`. This mode accepts only an unchanged macro. The normal
mode rejects it. Neither path generates a release.

The comparison uses zero database unit tolerance and includes instances,
properties and text. It checks exclusive ownership of the CDR hierarchy,
compares the original with the published macro, reads the staged chip
back, compares the new macro and verifies every remaining cell including
the TX ring and top routing. Empty layer definitions are aligned for
comparison. A staged stream still needs the updated source, manifest,
extraction, fill, electrical checks and full chip sign-off.

## Stage the route inputs

Run `python3 -B stage.py stage "$old" "$d"` with the original RF run and
a new directory. This checks the signed route evidence and the separate
list of assembly inputs. It copies route provenance and placement data,
leaving old sign-off results, both streams, cell ownership and the RF
metal probes out. Use the original chip directory as /chip and the new
chip directory as /stage. The replacement tool verifies and rebuilds
cell_owner.json using the same ownership rule as kl_stream.py.

After fill, run the pinned obs/metal.py with the new run mounted as /run
and its obs directory as /out, both read-only. Pass chip/pt_chip_top.gds
and fill/analog_filled.gds separately and capture stdout as obs/unfilled.json
and obs/filled.json respectively. Run `python3 -B stage.py propose "$d"`
to generate route/eco.sha256. Review the physical change, all six marker
boxes on both streams and the manifest delta before adding the v11
reference to the sign-off tree.

## First unfilled RF candidate

The 3b2023c9 macro yielded ba5b247c on the v9 route. The 1.8.3
antenna and main checks counted zero violations. The raw LVS report
retains the existing v9 discrepancies. Every field except the two
runtime values agrees with v9 and the project gate reports zero
unapproved findings. Check the archived results with
`python3 -B check_vf.py`. Supply the new run directory as an optional
argument to verify its GDS digest and associated reports.

The original main DRC launcher was interrupted. The same KLayout
container continued. The archived command, exit status from docker
wait, full container log and raw marker database were recovered from
that run. The wrapper metadata was reconstructed from the command,
start time and rechecked GDS digest. The later release gates still
need fresh results on the filled stream.
