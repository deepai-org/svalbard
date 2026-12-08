# MOD-05 evidence audit, pt_wired (v6 Item 3, A-audit, 2026-12-08)

Run audited: v5rel-wired (`masters.json`), 45 shortlist blocks from `integration/release/evidence_audit.py`.
No block found dead.

Method:
- XOR: `xor.py` (KLayout, flattened top, every layer) of the shipped GDS against the evidenced/pre-INT-37 bytes from git (`xor.txt`).
- Read-back LVS: `scratch/evidence-audit/rb_lvs2.py` (Magic `gds read` of the shipped bytes, netgen and a device census) against the netlist that the function evidence simulated (`lvs/summary.jsonl`, `lvs/<block>/`).
  - `lvs/nodiode/` holds the clockmux/clk_obs16 rerun with antenna diodes stripped from both sides.
- New benches (ngspice, analog image bd7a702b) are in `bench/<block>/`. Each has a negative control.
- Per-block records: `projects/programmable_transceiver_platform/verification/mod05/wired/<block>.json`, with the full shipped sha. They are written by `write_records.py`.

Verdicts:
- DERIVED-OK: the shipped bytes equal the evidenced bytes plus a known transform. The transforms are INT-37 LVPWELL, ASM-10 port antenna diodes (VSS anode) and DCF taps.
- COVERED: a function record exists on the shipped bytes, or on a netlist the shipped GDS LVS-matches; foundry cells are also COVERED.
- STALE->RERUN: rerun on the shipped extraction.
- NONE->NEW: new alive bench.

| block | sha8 | verdict | function evidence | note |
|---|---|---|---|---|
