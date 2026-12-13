# INT-41 by-name findings on the v9 streams

The raw LVS verdict remains false on both chips. The exception inventory
in v9.json identifies every net, member and pin count. All 19 records equal
their signed v8 counterparts. Run `python3 audit.py /path/to/scratch/release`
and compare stdout to v9.json. This rechecks the reports, sign-off gate
results, v2–v9 compatibility and negative controls. It does not re-extract
the chips. Run the assembly lvs_short_gate.py self-test for each chip too.

| Finding | Wired | RF | Disposition |
|---|---|---|---|
| Internal wiring only | 6 | 9 | Unlabelled via arrays on the specific nets listed below |
| VDD and VSS | 2 | 2 | Digital supply aliases plus unlabelled via and provider members. Wired VSS also has the two pad substrate pairs. |

The common via_26 entries are RAIL_pll, VREG_TX and VREG_CDR. Wired also
has RAIL_wired_cap, RAIL_wired_tx and TERM_VCM. RF also has RAIL_lo,
RAIL_lod, RAIL_rf_tx, RF_TX_N, RF_TX_P and VDD_LO. VDD_LO includes via_20.
The black-box check flattens via cells. Both independent black-box checks
passed. The v9 reports still contain one wired and seven RF single-pin
entries that cannot be checked by name. No exception here qualifies those
entries or converts the raw KLayout comparison into a pass.

The digital supply stripes lack explicit connection pins (PDS-25). The
macro supply and grid checks passed. VDD and VSS aliases now require their
own matching rail. The provider ground rail and filler are internal only on
VSS. The wired pad exception matches the two exact pad_wire_tx substrate
pairs in integration/signoff/lvs/top_lvs_bb.py. Crossed pairs, incomplete
pairs, another net or a different instance require investigation.

The earlier checker accepted an arbitrary unlabelled internal cell and a
digital VDD alias even on VSS. The checked-in chip tables now distinguish
internal wiring from allowed aliases. Only literal (net, member) pairs are
accepted. New layouts must justify new pairs. The 47 available historical
RF pre-route checks retained their decisions (40 accepted, seven rejected).

### Deferred cleanup

The wired layout owner (A) carries the eight wired exceptions, including
the two pad substrate pairs. The RF layout owner (B) carries the eleven
RF exceptions. Each owner should add explicit via and supply labels,
coordinate macro pin changes with digital integration under PDS-25, then
repeat extraction and both LVS comparisons before removing any exception.
The other owner reviews the changed inventory. Any unexplained new pair
blocks promotion.
