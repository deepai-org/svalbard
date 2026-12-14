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
