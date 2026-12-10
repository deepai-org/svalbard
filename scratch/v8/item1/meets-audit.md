# Performance-requirements "meets" audit (v7 release = v6 GDS), 2026-12-10

Read-only. Ledger: /home/ubuntu/svalbard-coord/projects/programmable_transceiver_platform/spec/performance-requirements.json (194 rows: 1 meets, 18 marginal, 25 fails, 150 unverified).
Shipped masters: /home/ubuntu/svalbard-v6rel/scratch/integration/v6rel-wired/masters.json and /home/ubuntu/svalbard-v6b-rfrel/scratch/integration/v6rel-rf/masters.json (sha = first 16 hex of the GDS sha256).

## Upgrades to `meets`

| id | chip | proposed status | evidence path(s) | gds sha found | why every criterion is met |
|---|---|---|---|---|---|
| none | | | | | No row passes all three tests. |

Method: for every row, each evidence path was opened and searched for any shipped master sha (16-hex prefix). Then every committed JSON in the tree that carries a shipped sha was mapped to the rows it could support. 23 rows cite a file with a shipped sha. In each case the file shows layout, LVS or pad identity, not the performance number. Or the row's own basis names a missing criterion. Or an open risk covers the row.

## Near-misses (what is missing)

- **WR-DPHBR-RL** (wired, marginal, limit >= 10 dB to 1.35 GHz). RX pad_hspad a6 gives 11.48 dB at 1.25 GHz and >= 10.05 dB at 1.5 GHz at every corner. The numbers come from /home/ubuntu/svalbard/scratch/pads-core/esdopt/hs/sec/bench/a6r*_rail-ac.json (dated 2026-11-19). Those files carry only a model sha, no GDS sha. They predate the top-edge pins (11-23), the Magic fix (11-24) and the pad_cup/LVPWELL change (11-28). pc47-hspad-a6.json does carry the shipped sha 5aeefe39, but it holds no RL numbers. It also records `gds_sha256_now` 074d5fb5, which is not the shipped sha; this inconsistency should be resolved. The analysis is die-level only. Needed: an AC rerun on a model extracted from the shipped 5aeefe39 GDS, with that sha in the output.
- **WR-3G1-RL** (wired). The RX side meets. The TX pad_txpad a16 has only a tt sample at 14.09 dB (0.5 GHz) and 7.41 dB (1.25 GHz). There is no 625 MHz or 1.5625 GHz point, and no shipped-sha evidence for the RL numbers.
- **WR-GBE-TXSWING / WR-SDI-TXSWING / WR-SATA-TXSWING** (simple swing minimums). The TX core pt_wiredtx8 is "staged" with an empty sha in shipped masters (actual file sha d5005e37...). No evidence can hash-match it. There are no real-chain s16 rows (WTX-08 and WTX-03 open).
- **WR-SLICER-OFFSET**. Systematic offset is -3.8 mV against 10 mV. Random mismatch MC and the fine-trim residual are missing. slicer-evidence carries no shipped GDS sha. MT-01 and WRX-03 apply.
- **WR-100TX-TXLVL / WR-100TX-RL**. Overshoot is unmeasured, and RX-side RL is not simulated. The evidence is scratch RESULT.md without a sha, on the unhashed pt_wiredtx8.
- **WR-100TX-RXTH**. vthdac-evidence.json matches the shipped 8a95c5fd, but it gives only the DAC-output range and LSB (11.2 mV). The input-referred range (>= +/-250 mV) and LSB (<= 4 mV) are not shown.
- **WR-PLL-JIT**. pll_ring-evidence.json matches the shipped cb629576 (DJ verdict). RJ is not simulated. TIM-05, TIM-38 and TIM-39 are open.
- **RF-QVCO-RANGE / RF-CS-HOP**. The range passes at nominal corners, and hop settling is 39-62 us against 75 us. Both use a behavioural loop only and scratch notes without a sha. LO-04, LO-10 and LO-17 are open.
- **WR-USB-RL** (45 ohm +/-10 %). termination-evidence.json (shipped c19445d7) covers the CM shunt and ground switch, not the HS differential 45 ohm. USB-02 and USB-03 are open.
- **"none"/mapping rows** (WR-GBE-SSC, WR-TMDS-SSC, WR-TMDS-PPM, RF-PROF-ZIGBEE/MATTER, RF-CS-ANT). These have no circuit criterion, or they inherit unverified rows. They have no shipped-GDS evidence, and the open risks WRX-01, TIM-08, RFT-03, LO-04 and HL-05 are attached. If they should count as satisfied by definition, that is a ruling for the user (e.g. an n/a status), not a `meets`.

## Side findings

- The hash check in verify_release.check_evidence_hashes only fires for a .json evidence file with top-level `block`/`cell` and `gds_sha256` keys. Of the evidence files that carry a shipped sha, only pll_ring-evidence.json and pll_ring_core-evidence.json have the `gds_sha256` key. The rest keep the sha under `source_hashes`/`sha256`/`layout`, and .md evidence is never checked. In practice the gate verifies almost nothing.
- The existing `meets` row WR-USB-FSLS fails test 2 as written. Its only evidence is ../../scratch/pads-core/esdopt/usb/STATUS.md, a markdown file with no GDS sha, and it is not in the coord tree.
- Shipped masters with no sha: wired pt_wiredtx8 and pt_ptrim, plus the GF IO cells on both chips.
