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
these findings or qualify analog performance. This snapshot covers physical
reports only. Rerun verify_release.py against the appropriate v8 baseline
for each bundle including its current ERRATA and LEDGER.
