# v9 physical report comparison

Run `python3 check.py` with Python 3.11 or later to audit the archived reports.
Add `--rf /path/to/pt_rf/v9 --wired /path/to/pt_wired/v9` to check each archived
file and hash the two delivered GDS streams in place. The source records bind
unfilled signoff to the raw GDS hashes. Shuttle precheck used the filled hashes.

Both bundles completed all 17 steps with five empty report databases each.
The zero-area category counts differ by one. See the sibling area audit for
the RF layer remap and direct polygon checks. Both route comparisons to v8
have no alarms, missing nets or waivers. The RF stage also includes the
earlier route-regress.json which agrees with the ledger run.

The raw LVS comparisons are false with 11 RF and 8 wired findings under the
existing INT-41 signoff treatment. Empty precheck reports do not resolve
these findings or qualify analog performance.

## Release inventories and errata

Each chip directory includes its complete inventory, ERRATA.md and LEDGER.md.
The check regenerates the per-chip risk table from the current register and
compares every row. Run from the same repository revision to reproduce the
snapshot. With both live paths it also checks the file sets and hashes of all
100 RF and 26 wired files, then regenerates the notes using each release's
input. The RF notes include a supplement in verification/packet. The only
ignored header difference is the generating commit. Use verify_release.py
against each signed v8 baseline for the full release tests.

RF has 165 risk rows and all 100 requirements carried as errata. Wired has
134 risk rows and all 123 requirements carried as errata. The 188 block
checks per chip are separate. The earlier RF ground-link reports describe
the rejected d1209c1b raw trial. See rf-placement/spacing-eco/review for
the accepted physical checks on raw 32951a5c and precheck/candidate for
the P&R exclusion comparison on these exact raw and filled streams.
Independent coordinator acceptance is still required.
