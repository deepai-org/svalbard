# RF final DEF audit

The v9 ground-link hand edit has no new detailed-routing run. The parent
router reported 22 violations. OpenROAD check_drc reports 17 on the parent
and 6 on the edited DEF using identical frozen nets and refined abstracts.
The six remaining same-net boxes were solid metal in both streams. These
measurements differ from the router's internal count. The harness retains
the original count as provenance and applies the existing numerical limit
to the final report. It additionally requires a subset of the parent
markers and physical coverage of every residual marker.

The manifest pins the exact candidate and the supporting reports. To inspect
a run, compare route/eco.sha256 against rf-ground-link.sha256, then run
sha256sum -c against that reference from the run directory. The harness
also replays obs/route.patch against obs/parent/routed.def. The frozen
settings mirror the routing run. The 813 fixed nets need separate terminal,
width, LVS and foundry-deck checks. This audit cannot replace those gates.
Any changed inputs require a fresh review.

The spacing repair supersedes the ground-link stream after 585 foundry
markers. Replay repair.py against the original ground-link run to reproduce
routed.def, edited-fixed.def and changes.json. The replay changed 29 fixed
nets and zero automatically routed nets. The original design.def remains
pinned. Its comparison in frozen-delta.json detects ten nets with segment
or via changes and one rule change (VREF_CONV). The other 19 edits adjust
end extensions that the segment comparison ignores. The exact DEF hash and
patch replay cover those extensions. routed-frozen.json compares all 813
nets against the revised fixed specification in edited-fixed.def.

## v11 CDR macro changes

Keep the v9 references intact for replay. Once the new layouts have
been reviewed, use rf-ground-link-v11.sha256 or wired-six-a-v11.sha256
in this directory and put an exact copy in the run's route/eco.sha256.
The tool accepts only the two pinned versions. The v11 reference must
keep the order, paths and hashes of all v9 route inputs. Both chip and
filled GDS digests must change. For RF also rerun obs/metal.py on each
new stream and replace the two probe digests. Preserve the original
placed.gds as route provenance. Verify the exclusive CDR change and
unchanged macro pins before pinning the new reference. Replay the full
physical sign-off and its negative controls on the resulting run.
Run `python3 test_eco_manifest.py` for manifest selection controls.
- `wired-six-a-v11.sha256`: v11 wired = v9 six-a routed DEF unchanged; only `chip/pt_chip_top.gds` (pt_pll_ring ECO swap, sha 3587ceb7) and its `fill/analog_filled.gds` change.
