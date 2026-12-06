# Svalbard programmable transceiver

Two GF180MCU mixed-signal chips that give an FPGA the analog interfaces its ordinary GPIOs lack: **`pt_rf`**, a
2.4 GHz I/Q radio, and **`pt_wired`**, a multi-rate wired serial lane with USB 2.0. Each chip is self-sufficient (its
own power-up, reset, SPI, host link, bias and debug) and sits on its own wafer.space slot; both are built from one
block library and one RTL source. The chips have no protocol logic and no protocol profiles: they expose clocks,
pads, gain, filters, converters and a raw transport, and the FPGA supplies coding, framing, MAC and modem. An SPI
port configures each chip; a ten-bit parallel link per direction carries payload.

This is a pre-silicon design. Nothing here is demonstrated silicon or protocol compliance.

Planning a release: [`BUILD-TIMES.md`](BUILD-TIMES.md) lists how long each build step takes and how often steps repeat.

## What the chips do

| Use | Target interfaces | Stays in the FPGA / on the board |
| --- | --- | --- |
| Serial links (`pt_wired`) | PCIe Gen1 x1, 1000BASE-X / SGMII, 2500BASE-X and one XAUI lane (3.125 GBd), SATA Gen1 and Gen2, 100BASE-TX raw path | Coding, PCS/MAC, link management; magnetics for twisted pair |
| Video (`pt_wired`) | DisplayPort RBR and HBR (one lane), HDMI/DVI TMDS at 720p and 1080p (three chips, one per lane), HD-SDI | Encoding, lane alignment, sidebands; coax driver/equaliser for SDI |
| USB (`pt_wired`) | USB 2.0 HS / FS / LS, device and host | Packets, CRC, bit stuffing, NRZI; VBUS switching |
| Radio, 2.4–2.5 GHz (`pt_rf`) | 20 MHz Wi-Fi (HE20 waveform target), Bluetooth LE (1M, 2M, Coded, Channel Sounding), Bluetooth BR/EDR, IEEE 802.15.4, 2.4 GHz LoRa, custom I/Q | Modem, synchronisation, FEC, MAC; balun, band filter, antenna switch |
| Generic | Continuous line rate 0.48–3.24 Gb/s (`pt_wired`, lower by oversampling); capture and playback memory, pattern generator and checker (both) | Everything protocol-specific |

Requirements with their IDs are in [`spec/interface-requirements.md`](spec/interface-requirements.md) and
[`spec/performance-requirements.md`](spec/performance-requirements.md) (each row tagged rf, wired or both).

## Scope and boundary conditions

- **Full scope across the pair.** Every interface above, including the 2.7–3.24 Gb/s wired rates, is on one of the
  two chips. Off chip are only passives, the FPGA and a fallback LNA (in addition to the on-chip LNA). A target may
  be missed only where GF180MCU makes it physically impossible.
- **Which block is on which chip:** [`spec/chips.json`](spec/chips.json) (islands, register fields) and
  `scratch/reviews/split/assignment.md` (every instance, pad, field, module and requirement row). Shared
  infrastructure (POR, SPI, host link, digital macro, core bias, island switches, ATB, reference input, TX ring) is
  instanced on both chips from the same source. No mode needs both chips. `pt_rf` is TDD with warm TX and RX; `pt_wired`
  is full duplex. Lower RF bands, on chip or through board frequency conversion, are stretch goals with no evidence yet.
- **No dead chip.** Each die must power up safely, answer SPI and be observable even if every ambitious block
  fails: default-off supply islands, isolation clamps, two analog test buses, clock and status observation pads,
  and fallback routes (external LO, external LNA, forwarded clocks, bypasses) for the risky blocks.
- **Package:** the wafer.space chip-on-board only, one per chip. Fixed die 3.932 × 5.122 mm, one fixed 74-wire bond
  layout (no custom, double or down-bonds; the free signal sites of each chip carry extra supply / ground bonds), 14 × 16 mm board with a 70-pin mezzanine connector. The nearest signal passive is
  on the carrier board, 3–7 mm of COB trace plus the connector away.
- **Operating window:** junction 22–32 °C, die supply 3.15–3.35 V, all process corners. The board sets each die's
  supply at bring-up from its measured speed, up to a 3.50 V setpoint for slow dies. Safety (no damage, latch-up or
  lock-up) holds over 0–3.63 V and 0–85 °C.

## Architecture in brief

- **RF (`pt_rf`):** on-chip LNA, I/Q passive mixers, one shared I/Q baseband filter bank for receive and transmit, two SAR
  ADCs, two DACs, upmixers, summer and RF driver. The LO is an on-chip quadrature LC VCO with an integer-N loop; an
  external quadrature LO on the `REF_IN` / `AUX_CLK` pad pairs is the fallback.
- **Wired (`pt_wired`):** programmable termination, CTLE, slicer, capture and CDR on receive; serializer and pad
  driver on transmit, with TMDS as a configuration of the same output stage. USB shares the wired receive path and
  has its own pad pair and line driver. A forwarded wire clock enters on the `AUX_CLK` pad pair.
- **Clocks (both):** two ring PLLs. The TX ring makes the host word clock and (on `pt_rf`) the converter clock
  (host_follow); the CDR ring recovers the wire clock on `pt_wired` and is the second host-clock route on `pt_rf`.
- **Digital:** one standard-cell macro per chip from one RTL (`rtl/pt_digital_macro.sv`, parameter `PT_CHIP`: 1 = `pt_rf`,
  2 = `pt_wired`; hardening configurations `verification/digital_hardening/{rf,wired}/`, outlines 1716 × 1365.6 µm and
  1676 × 1592.96 µm) with SPI, the generated register file, the
  control decode for every analog pin, the framed host transport, capture/playback memory, pattern
  generator/checker, frequency counters, USB FS/LS line logic and the supply/clock monitor.
- **Infrastructure:** POR with a strap-selected bypass, bandgap and bias distribution, supply islands behind
  default-off switches (`pt_rf`: rf, pll, conv, debug groups; `pt_wired`: wired, pll, debug), custom pad families
  and provider digital pads.

[`spec/block-diagram.md`](spec/block-diagram.md) describes the chains, instances, clocks, islands, pads and modes.

## Decisions in force

Standing rules are in `scratch/reviews/MANDATE.md`; these are the ones that shape the design files.

- **Two chips** (`scratch/reviews/SPLIT-PLAN.md`): one block library and one RTL, instanced per chip, never copied.
  One register map with a per-chip view (fields of the other chip are not stored and read 0; `status.chip.id`).
- **Packaging:** wafer.space chip-on-board per chip; its 70-pin connector plugs into a test board that carries all test
  circuitry ([`spec/package-channel.md`](spec/package-channel.md), [`spec/test-board-models.md`](spec/test-board-models.md)).
- **Pad ESD, option A:** primary diodes inside every custom pad site, tied straight to the ring rails. Back-feed into
  an unpowered die is accepted; the board sequences supplies (B53 in [`spec/board-requirements.md`](spec/board-requirements.md)).
  Pad evidence uses R+C extraction with the return path modelled.
- **Per-chip supply trim:** slow dies run at a raised supply up to a 3.50 V setpoint, set at bring-up from the measured
  speed; slow-corner results are reported untrimmed and trimmed.
- **Metal5 belongs to the top power grid:** blocks draw Metal5 only as declared exceptions; top routing crosses a block on
  Metal4/5 only where it declares them free ([`integration/assembly/README.md`](integration/assembly/README.md)).
- **Evidence:** extracted netlists with real neighbours (pad, package, ring, regulator) at every in-window corner incl.
  sf/fs; a block is published only with a hash-matched evidence record and an independent review.

## Current status

Pre-silicon. Ready-to-submit layouts exist for both chips (`v0`–`v4` published on GitHub Releases; latest `v4`); each revision replaces the previous one as deficiencies are fixed, and the latest revision at the shuttle deadline ships.

| Release | Source (tag) | Result | Files |
| --- | --- | --- | --- |
| `pt_rf` v4 | `pt_rf-v4` | precheck 1.8.2 all `0`; `signoff.sh` 15/15; LVS by name `0`; K1–K11 PASS; `verify_release --baseline v3` `READY` (0 regressions); `LO-16` `lo_txbuf` fix (closes `RFT-06`), `KSET=analog` fill (`INT-40` closed), strapped rails (`PDN-18`) | [GitHub release](https://github.com/deepai-org/svalbard/releases/tag/pt_rf-v4) |
| `pt_wired` v4 | `pt_wired-v4` | same precheck 1.8.2, all `0`; `signoff.sh` 15/15; K1–K11 PASS; `verify_release --baseline v3` `READY`; strapped rails (`PDN-18`), `PDN-13` hooks | [GitHub release](https://github.com/deepai-org/svalbard/releases/tag/pt_wired-v4) |
| `pt_rf` v2 | `pt_rf-v2` | wafer.space precheck 1.8.1 (PDK fill `2fdf40d`): `0` DRC / antenna / density / zero-area; LVS by name `0`; layout `chip_smoke` PASS; `verify_release` `READY`; v2 digital macro (`9651fbd0`) + reworked `rxmix`/`bbfilter` + `VDD_LO` decap + `INT-42` DRC-clean antenna diodes | [GitHub release](https://github.com/deepai-org/svalbard/releases/tag/pt_rf-v2): GDS, OAS, `ERRATA.md`, `LEDGER.md`, provenance, reports |
| `pt_wired` v2 | `pt_wired-v2` | same precheck 1.8.1, all `0`; LVS by name `0`; layout `chip_smoke` PASS; `verify_release` `READY`; v2 digital macro (`c94567fc`) + `KSET=analog` fill keep-outs (`INT-40` closed) + `pad_wirepad` 6 V pull-ups (`PAD-18` closed) + `WRX-02` closed + `WTX-13` mitigated | [GitHub release](https://github.com/deepai-org/svalbard/releases/tag/pt_wired-v2) |
| `pt_rf` v3 | `pt_rf-v3` | wafer.space precheck 1.8.2 (PDK `90e033ba`): all `0`; `signoff.sh` 15/15; LVS by name `0`; chip-killer checks K1–K11 PASS; `verify_release --baseline v2` `READY` (0 regressions); `ESD-08` closed, `PDN-19` crowbar fixed, heavy-pin multi-cut hooks; trunk straps deferred to v4 (`PDN-18`) | [GitHub release](https://github.com/deepai-org/svalbard/releases/tag/pt_rf-v3) |
| `pt_wired` v3 | `pt_wired-v3` | same precheck 1.8.2, all `0`; `signoff.sh` PASS; K1–K11 PASS; `verify_release` `READY`; same v3 fixes (`ESD-08`, `PDN-19`, `WRX-24`, `PAD-16`) | [GitHub release](https://github.com/deepai-org/svalbard/releases/tag/pt_wired-v3) |
| `pt_rf` / `pt_wired` v1, v0 | `pt_rf-v1`, `pt_wired-v1`, `pt_rf-v0`, `pt_wired-v0` | Superseded earlier tapeout checkpoints (all precheck 1.8.1 `0` violations) | [GitHub releases](https://github.com/deepai-org/svalbard/releases) |

Each release's `ERRATA.md` (generated by [`integration/release/errata.py`](integration/release/errata.py) from the risk
register plus `integration/release/notes-<chip>.md`) is the list of known defects and bring-up rules for that silicon,
and `LEDGER.md` (generated by [`integration/release/verify_release.py`](integration/release/verify_release.py)) records
the audited requirement-to-evidence/risk status and baseline diff.
How a release is made: [`integration/release/README.md`](integration/release/README.md).

| Area | State | Owner doc |
| --- | --- | --- |
| Chip connectivity | `check_top.py` passes on both chips (no demand or staged instances left); K1 full-chip connectivity extractor binds 100 % of instances (`263/263` `pt_rf`, `295/295` `pt_wired`, incl. provider pads and all macro `c_*`/`s_*` ports) | [`integration/chips/decisions.md`](integration/chips/decisions.md) |
| Digital macro | v2 macros routed clean (`pt_rf` `9651fbd0`, `pt_wired` `c94567fc`; DRC, LVS, XOR, antenna all `0`; GLS pass) with all round-4 safety interlocks (`PP-02/04/05/07/08/10a`, `refvcm` always-on, `RFT-07`, `INT-04`) plus v2 fixes (`ISL-05`, `RFT-08`, `DIG-12`, `USB-04`, `DIG-11`, `BRD-03`, `CDC-03`, `DIG-13`, `DBG-04` RTL). Boot path (POR, SPI, reset, regfile, `host_word_clk <= 110 MHz`) closes at untrimmed `ss / 3.15 V`; full-speed slow dies use the `3.50 V` trim | `spec/risk-register.md` DIG-01, DIG-08/09, DIG-11..13 |
| Chip assembly | Both chips assembled on real geometry: power grid, supply plates, decap arrays, DRC-clean antenna diodes (`INT-42`), top routing, and post-route gates (`place_lint`, `preshort`, `route_gate`, `route_rc_gate`, `check_padsup`, `kl_wellmerge`, `kl_shortcheck`, uncapped `lvs_short_gate`). `pt_wired` ships `KSET=analog` dummy-fill keep-outs (`INT-40`) | [`integration/assembly/README.md`](integration/assembly/README.md) |
| Sign-off & release | Fill, DRC, LVS, layout-mode `chip_smoke` (with 3-cut negative control), analog `bootpath` RCX+ngspice, chip-killer audits (`integration/killers/` K1–K11), and official wafer.space precheck (`release.sh`, default `PC_VER=182` = Precheck 1.8.2 / PDK `90e033ba`; v0–v2 used 1.8.1), gated by `verify_release.py` | [`integration/signoff/README.md`](integration/signoff/README.md), [`integration/release/README.md`](integration/release/README.md) |
| Blocks (both chips) | v2 ships reworked `rxmix`/`bbfilter` (`RFR-17`) and `0.91 nF` `VDD_LO` decap (`LO-11`) on `pt_rf`, and `pad_wirepad` 6 V pull-ups (`PAD-18`), `WRX-02` closure (`0/104` down to `40 mVppd`), and `WTX-13` mitigation on `pt_wired`. Open errata (top-level switched-rail/RF/HS routing `PDN-18`/`INT-39`, `pt_rf` `INT-40` keep-outs, LO spur `LO-11`, `WRX-01` CDR closed-loop proof, serializer jitter `WTX-08`, etc.) are tracked per chip in `ERRATA.md` and `spec/risk-register.md` | per-family `analog/<family>/README.md`, `spec/risk-register.md` |
| Observation and bring-up (both) | Per-block observation paths and one bring-up sequence per chip (`>= 50 ms` POR wait, `<= 110 MHz` pre-trim `host_word_clk`, `TIM-40` `pt_pll_vreg2` sequence); reference software runs against the RTL (`BRD-03` closed) | [`spec/observation.md`](spec/observation.md), [`spec/bring-up.md`](spec/bring-up.md), [`tools/bringup/README.md`](tools/bringup/README.md) |

Risks: [`spec/risk-register.md`](spec/risk-register.md) (the only list). Gates before submission:
[`spec/tapeout-plan.md`](spec/tapeout-plan.md) and [`spec/v4-plan.md`](spec/v4-plan.md).

## Source of truth

| Subject | File |
| --- | --- |
| Chip connectivity (every instance, pin, pad, island) | [`integration/chips/rf/chip.conn`](integration/chips/rf/chip.conn) and [`integration/chips/wired/chip.conn`](integration/chips/wired/chip.conn), both including [`common.conn`](integration/chips/common.conn); checked by `integration/chips/check_top.py <chip>`; masters in `masters.txt`, macro control ports in `ctl_ports.txt` |
| Bond map of each chip | `integration/chips/<chip>/bond_map.txt` (all 74 sites) |
| Chip-level structural RTL | `integration/chips/<chip>/generated/pt_chip.sv`, generated from the conn by `integration/gen_pt_chip.py` |
| Registers | One address map, per-chip view (fields of the other chip not stored, read 0; `status.chip.id`). `rtl/gen/gen_regfile.py` generates `rtl/pt_regfile.sv`, the `pt_regmap_*` headers and [`spec/register-map.md`](spec/register-map.md) / `.json` from `spec/analog-architecture.json` and `spec/debug-controls.json`. Never edit the generated files |
| Digital/analog boundary | [`integration/macro-contract.md`](integration/macro-contract.md) |
| Host transport | [`spec/streaming-transport-v2.md`](spec/streaming-transport-v2.md) |
| Requirements | [`spec/interface-requirements.md`](spec/interface-requirements.md), [`spec/performance-requirements.md`](spec/performance-requirements.md) |
| Risks (the only risk list) | [`spec/risk-register.md`](spec/risk-register.md) |
| Ground-truth numbers and their confidence | [`spec/design-assumptions.md`](spec/design-assumptions.md) |
| Supplies, islands, grid, decap | [`spec/power-delivery.md`](spec/power-delivery.md) |
| Board, carrier and FPGA obligations | [`spec/board-requirements.md`](spec/board-requirements.md), [`spec/fpga-connection-plan.md`](spec/fpga-connection-plan.md) |
| Package channel | [`spec/package-channel.md`](spec/package-channel.md) |
| Tapeout tests and plan | [`spec/tapeout-plan.md`](spec/tapeout-plan.md), per-block state in `spec/tapeout-readiness.json` |
| Block deliverables | [`spec/block-deliverables.md`](spec/block-deliverables.md) |

## Directory map

| Path | Content |
| --- | --- |
| `rtl/` | Digital macro RTL; `rtl/gen/` holds the register generator and its outputs |
| `sim/` | RTL test benches and the FPGA-side reference transport |
| `integration/` | Chip-level netlist generator, core-bias generator, provider pad wrapper, macro SDC, macro contract |
| `integration/chips/` | Per-chip connectivity, bond maps and `run.sh` (`rf/`, `wired/`), the shared part (`common.conn`), the checker, isolation audit, boundary and mode simulations |
| `integration/assembly/` | Full-chip floorplan, power grid, top routing and GDS per chip (`run.sh <rf\|wired>`) |
| `integration/signoff/` | Fill, DRC, LVS and shuttle precheck (`PC_VER=182` default) on the assembled GDS |
| `integration/killers/` | Chip-killer audit suite (K1–K11: full-chip connectivity, PDN/IR, oxide stress, bootpath/POR, DRC, fill/keep-outs, well/latch-up, structural polarity, etc.) |
| `integration/release/` | Release script (`release.sh`), `errata.py`, per-chip `notes-<chip>.md`, and independent gate/ledger checker (`verify_release.py`) |
| `analog/<family>/` | Schematics, layout generators, extracted netlists and evidence per block family: `core_support`, `island_support`, `pads`, `timing`, `pll_vreg`, `rf_rx`, `rf_tx`, `converters`, `wired_rx`, `wired_tx`, `decap`, `characterization` |
| `spec/` | Requirements, register map, power, package, board, observation, bring-up and tapeout documents; machine-readable inventories (`*.json`) |
| `tools/bringup/` | Bring-up reference software over an abstract SPI and board ([note](tools/bringup/README.md)) |
| `verification/` | Check scripts, formal jobs, the digital hardening flow (`digital_hardening/`); `reference_afe/` is a paused reverse analysis of a published GF180 AFE, not evidence |
| `system_model/` | Behavioural Python model of the architecture ([guide](system_model/README.md)) |
| `evidence/` | Stored reports of checks |
| `docs/diagrams/` | Generated block diagram from `spec/analog-architecture.json`; out of date (its `--check` fails); the current structure is [`spec/block-diagram.md`](spec/block-diagram.md) |

## Running the main checks

From the repository root:

```sh
make transceiver-chip-top          # both chips (or -rf / -wired): connectivity, bond map, isolation audit, boundary sim
make transceiver-top-modes         # per chip: generated pt_chip.sv is current; register map vs cell pins; per-mode chip sim
make transceiver-chip-io           # per chip: SPI and pads through the provider pad models
make transceiver-ctl-blocks        # monitor, USB, wired TX/RX control, POR path, SPI race
make transceiver-regfile           # register generator outputs are current; register file checks
make transceiver-digital-rtl-checks   # transport, FIFOs, gearboxes, frequency counters, end-to-end RTL benches
make transceiver-tapeout-readiness    # per-block tapeout test counts
make transceiver-contract          # interface contract (per-chip bond ledger) and power checks
make transceiver-block-kldrc BLOCK=<name>   # precheck-deck KLayout DRC and antenna for one block
```

`integration/chips/<chip>/run.sh` regenerates `integration/chips/<chip>/generated/` and runs connectivity, bond-map, isolation, and boundary checks.
Heavy jobs: `make transceiver-digital-hardening-rf` / `-wired` (place and route of one macro configuration),
`make transceiver-digital-synth-area` (cell area of both configurations), `make transceiver-chip-assembly` (floorplan,
grid and top routing of both chips, about 1 h each; sign-off stages in `integration/assembly/README.md`).

Release a chip (fill, official precheck, bundle with `ERRATA.md` and provenance under `scratch/release/pt_<chip>/v<N>/`):
`integration/release/release.sh <rf|wired> <assembly run dir>`; see [`integration/release/README.md`](integration/release/README.md).
