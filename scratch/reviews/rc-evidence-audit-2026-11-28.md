# R+C evidence audit, 2026-11-28 (both chips, RF TX blocks excluded)

Trigger: RFT-07. rfdriver published 7.1 dBm from a C-only netlist and gets −10.7 dBm with full R+C. This audit asks
the same question of every other analog or custom block: what view did its performance evidence use?

Rerun versus read. The inventory (table 1) was **read** from block records, READMEs, bench scripts and scratch.
Table 2 was **rerun**: seven blocks, extracted and benched here.

## Method (rerun blocks)

- **Extraction.** `scratch/reviews/rc_audit/rcx.py` runs two Magic extractions on one flattened copy of the
  published GDS: a C-only reference, and full-coverage extresist (tolerance 0.001, simplify off, **supplies
  resisted**, only VSUBS ignored). It then applies the MANDATE 4a C repair (`converters/rcext.py` fixcap): ground C
  per net is rebuilt from the C-only run, and dropped coupling pairs are restored.
  - Every `x/<block>/rcx.json` reports coverage and a per-net ground-C cross-check. The max relative error is 0 on
    every block.
  - The nets left without R are poly-resistor internal nodes, MIM terminals and short gate stubs, except as noted
    in table 2.
- **Image.** The pinned canary image (`librelane-gf180-canary:2026.08`) is not on this machine. Magic 8.3.678 from
  the analog/KLayout image `sha256:bd7a702b…` was used instead (the same one rf_tx `RFTX_IMAGE` uses).
- **Benches.** Each block's existing bench was run unchanged, once on the published C-only netlist and once on the
  R+C netlist (drivers `wrx_rc.py`, `rfrx_rc.py`, `lovreg_rc.py`, plus `pll_vreg2_ext.py` through
  `PLL_VREG2_EXT`). All runs are tt / 27 C / 3.3 V unless noted, one at a time, at most 2 jobs.
  - Known-answer check: the C-only runs reproduce the published figures. lo_vreg gave 45.9 / 47.4 dB, equal to
    `ext_table.json`; rxmix_i gave 24.43 dB, equal to its evidence record.
- **Hand R cross-check (termination `TERM_VCM`).**
  - The pin strap is Metal5, 0.44 µm × 318 µm (read from the GDS with KLayout). At 40 mΩ/sq that is 29 Ω end to
    end. Extracted: 17–38 Ω along the trunk from the pin to the switch drains, plus ~18 Ω per drain tap
    (single-cut stack: contact 6.3 + vias 4.5 Ω each). This agrees.
  - Second check (pll_vreg2 `VOUT_CDR`), resolved 16:30. My first estimate assumed the port at the bottom label; Magic's
    port is the top pin (−13, 389.8 µm). The 20.8 Ω element R4 (`VOUT_CDR.n20` (−9.3, 242.4) µm to `VOUT_CDR.n140`
    (302.2, 23.7) µm, coordinates from `pt_pll_vreg2_flat.res.ext`, re-extraction kept in `x/pll_vreg2k/r`) is a real path.
    It runs from the Metal4 strap through **one Via3 cut** to a 4 µm Metal3 run (y 240.4, x −13..150.6), then **one
    Via2 cut** and a 0.4 µm Metal2 stub (x 150.1), to the Metal2 bar (203.6..397.6, y 23.7..28.7).
    The pieces identified by hand sum to 14 Ω; the rest of the path to the bar is not traced. In addition, each of the
    20 pass-device drain taps is 21.2 Ω (single-cut stacks), 1.1 Ω in parallel.
    Not an extraction artefact.

## Table 1: evidence view per block (read)

Views:
- **sch**: schematic only.
- **C**: C-only extraction.
- **R+C sig**: resistance on signal nets only (ideal supplies).
- **R+C both**: resistance on signal and supply nets.

Risk is the R-sensitivity rating, as briefed.

| Block | Chip | Key spec | Evidence view | Supply current | R risk |
|---|---|---|---|---|---|
| pt_lna | rf | NF ≤ 6, S11 ≤ −10 dB, IDD ≤ 19 mA | R+C both, 11 current nets only (mesh solver, `lna.rext.spice`); rest C | 15.1 mA | high (partly covered) |
| pt_lna_ind / pt_lna_deg | rf | – | analytic model only | – | high (no extraction) |
| pt_rxmix_i/q | rf | gain > 0, IDD ≤ 6.11 mA, offset after cal < 10 mV | C (+ gate R in chain views) | 5.0 mA | high → **rerun** |
| pt_bbfilter_i/q | rf | f3, peaking ≤ 1 dB, 3.77 mA allocation | C | 5.2 mA | medium |
| pt_bb_tap | rf | gain ~0 dB, BW ≥ 20 MHz | C | 1.0 mA | medium |
| pt_adc_i/q | rf | ENOB/SFDR at 40 MS/s | R+C sig (rcext.py, VDD/VSS ideal); four-test C | 5.7 mA | high (supplies open) |
| pt_dac_i/q | rf | FS ±1 V, ≤ 4 LSB | R+C sig, static only | 1.9 mA | medium |
| pt_refbuf | rf | VREF 1.0 V, settling | C | 0.55 mA | high (low-Z reference) |
| pt_refvcm | both | VCM/VDD ≈ 0.5 | C | 15–29 µA | low |
| pt_core_bias_rf/_wired | rf / wired | 7.5–12.2 µA, VBG 1.19–1.23 V | C, trunk wire R not modelled | µA | medium (long trunks) |
| isw_* | both | drop ≤ 20 mV at 30–80 mA | drop: R+C both (`.pexrc`); soft start: C | 30–80 mA | covered (drop) |
| iso_clamp, atb_* | both | function, Ron | C | – | low |
| por | both | one release | R+C both (extresist tol 10) | µA | low |
| pt_char_* | both | ring/CML speed | C + gate R | 0.5–5 mA | low (characterisation) |
| pt_pll_ring | both | lock 480–810 MHz | R+C sig (`pll_ring.rc.spice`); nominal rows C | 5.3–8.5 mA | high (supplies open) |
| pt_pll_ring_core | both | as pll_ring | none (DRC/LVS only) | – | high (no evidence) |
| pt_pll_vreg2 | both | rejection ≥ 20 dB 10–200 MHz, DJ < 5 ps | C | 3–8 mA load | high → **rerun, FAIL** |
| pt_clockmux | both | 1 GHz pass/stop | C | 0.3–1.6 mA | medium |
| pt_prescale | both | 2.5 GHz /16 | C, tt only | 2.0 mA | high |
| pt_wordclk | wired | /5 /10 /20 at 810 MHz | C | 1.2–2.4 mA | medium |
| pt_lo_ext | rf | mixer gain vs square LO | C + bench Rg | 11.1 mA | high |
| pt_lc_qvco5 | rf | range, I/Q 80–100° | R+C sig (core), loads mixed | 16.6–19.3 mA | high (supplies open) |
| pt_lo_mmd | rf | divides to QVCO top + 5 % | R+C sig; fails ss | 18–36 mA | high (supplies open) |
| pt_lo_mmd_qdum, pt_lo_obs, pt_obs_pre4 | rf | balance / division | C | ≤ 6.7 mA | medium |
| pt_lo_vtdet, pt_lo_lf, pt_lo_pfdcp | rf | trip / lock / CP current | sch / behavioural / C | µA | low |
| pt_lo_vreg | rf | LO-11: ≥ 33 dB at 78.125 MHz, ≥ 22 dB at 156.25 MHz | C (hierarchical + hand Rg, 0.5 Ω VIN) | 25–30 mA load | high → **rerun** |
| pt_clk_obs16, pt_diff_clk_rx, pt_ring_osc, pt_vco_replica, pt_aosc | both | frequency / division | C | 0.4–9 mA | medium (diff_clk_rx long route: TIM-08) |
| pt_cdr | both | output current change < 15 %, offset < 0.25 | C | 0.22 mA | medium |
| pt_ctle | wired | gain / peaking per code, BW | C | 4.9 mA | high → **rerun** |
| pt_termination | wired | ground switch ≪ 45 Ω (bench < 3 Ω), TERM_VCM 1.2 V | C | 1.25 mA (17.8 mA switch) | high → **rerun, FAIL** |
| pt_detect | wired | squelch / disconnect thresholds | C | 2.2 mA | high → **rerun** |
| pt_slicer | wired | 0 errors at 3.24 Gb/s, offset ≤ 10 mV | C | 6–9 mA | high (not rerun) |
| pt_wrx_cap | wired | 0/200 errors | C | – | medium |
| pt_ptrim | wired | chain 0/112 | R+C sig | – | medium |
| pt_rxlevel, pt_rxselect, pt_wmon_sel, pt_vthdac | wired | BW / settling | C | ≤ 0.5 mA | low–medium |
| pt_wiredtx8 | wired | swing, jitter per standard | no published result; s16 R+C sig sanity run only | 52–53 mA | high (not rerun: heavy, needs supply-R re-extraction) |
| pt_usb_txdrv | wired | HS 360–440 mV | C | 1.2 mA | medium |
| wtx8_casbias, pt_wtx_hsbias, pt_txpad_bias | wired | pump / bias | C (hsbias evidence hash stale) | µA | low |
| tx_interlock, tx_steer, term_buffer | wired | lifecycle, loaded current | C (pad R+C crashes Magic) | 21–32 mA | high (not rerun) |
| pt_wtx_fallback_control | wired | digital vectors | C, not live-bound | – | low |

Summary: no block in the audited set has R+C evidence on its supply nets, except the LNA (11 nets), isw (drop
only) and por. The masters in `integration/chips/masters.txt` point at the C-only views for LNA, isw and por, and
at the schematic for pt_wiredtx8.

## Table 2: R+C reruns (alternating chips)

| Block (chip) | Metric | C-only | R+C | Limit | Verdict |
|---|---|---|---|---|---|
| pt_termination (wired) | USB HS ground switch Ron | 1.98 Ω | **51.5 Ω** | < 3 Ω bench, ≪ 45 Ω | **FAIL** (WRX-24) |
| | TERM_VCM divider; supply | 1.225 V; 1.25 mA | 1.229 V; 1.17 mA | 1.2 ± 0.1 V | pass |
| pt_lo_vreg (rf) | rejection 78.125 MHz, tt t6 / ss t1 | 45.9 / 47.4 dB | 34.2 / 35.8 dB | ≥ 33 dB | pass, margin 1.2 dB |
| | rejection 156.25 MHz | 39.2 / 39.7 dB | 25.1 / 26.5 dB | ≥ 22 dB | pass, margin 3 dB |
| | 1 GHz; VOUT | 39 dB; 2.697 V | 8.6 dB; 2.673 V | – | degraded |
| pt_ctle (wired) | peak gain, code 3 | 3.97 dB | 0.45 dB | – | degraded (all codes −2.5 to −3.6 dB) |
| | peaking, code 3 / BW code 7 / bypass BW | 6.44 dB / 12.8 GHz / 2.46 GHz | 4.37 dB / 9.4 GHz / 1.69 GHz | bench flags | bench pass; chain rows must be rerun |
| pt_rxmix_i (rf) | conversion gain: ideal LO / real LO tt / ss | 24.4 / 21.5 / 19.4 dB | 21.3 / 20.2 / 18.8 dB | > 0 | pass |
| | supply current RX | 5.04 mA | **3.42 mA (−32 %)** | ≤ 6.11 | pass, but the bias point moves; chain NF/IIP3 unverified |
| | raw TIA offset | 14 mV | 68 mV | < 10 mV after calibration | calibration range not rerun |
| pt_detect (wired) | all squelch / disconnect / FS / rx-detect cases | pass | pass | bench | pass; vref 0.497 → 0.540 V (+8.6 %), disconnect at CM 500 mV hit fraction 1.0 → 0.72 |
| pt_pll_vreg2 (both) | CDR VOUT at the ring load | 2.858 V | **2.648 V** | – | IR drop 210 mV |
| | rejection at 78 MHz (tran), ring DJ at 625 MHz, spur | 22.6 dB, 4.0 ps, −42 dBc | **7.5 dB, 26.4 ps, −26 dBc** | ≥ 20 dB, < 5 ps | **FAIL** (TIM-38) |

The pll_vreg2 C-only run uses the current `pll_ring.ext.spice` as its load, so it differs slightly from the
published record (f0 1014 vs 936 MHz). Both views used the same load.

Extraction notes:
- **lo_vreg.** Coverage is 26 of 134 routed nets. VIN, VOUT, VSS and the pass drain are fully resisted (93 k
  resistors). XCTL.G2 (1.47 pF, the pass gate) carries no R.
- **pll_vreg2.** INP and NB carry no R.
- **rxmix_i.** XX7_cz, XX8_cz and vbpf are capacitor plates.

## Not rerun (high risk, open)

- **wired:** pt_slicer, pt_wiredtx8 (needs supply-resisted re-extraction of the 52 mA serializer; its s16
  infrastructure ignores VDD/VSS), and the pad lifecycle cells (Magic crash).
- **rf:** pt_bbfilter, pt_lo_ext, pt_lo_mmd and pt_lc_qvco5 supply R, pt_prescale, pt_refbuf, and the ADC supplies.

## Files

- Scripts: `scratch/reviews/rc_audit/{rcx.py, netr.py, wrx_rc.py, rfrx_rc.py, lovreg_rc.py}`.
- Small results committed: `scratch/reviews/rc_audit/results/`. Netlists stay in the untracked `x/`.

## Round 2 (coordinator list, 2026-11-28 evening; in progress, updated as runs finish)

| Block (chip) | Metric | Reference | R+C (supplies resisted) | Limit | Verdict |
|---|---|---|---|---|---|
| pt_slicer (wired) | data, all 13 ring/rate/USB cases | 0 errors | 0 errors | 0 errors | pass |
| | untrimmed offset (worst of 8 samplers) | −2.6 (−3.8) mV | −32.5 (−39.3) mV | ≤ 10 mV after trim | pass at trim n3 (worst −9.3 mV); 3 of 7 trim steps spent on a systematic R offset |
| pt_prescale (rf+wired) | 2.5 GHz /16, tt | pass, 1.99 mA | pass, 1.99 mA | divides | pass (tt only, as published) |
| pt_lo_ext (rf) | run_timing tb_lo_ext (not the published joint3 bench) | fails in both views | LO swing at the switch gates 241 → 175 mVpp, duty 0.73 → 0.86, I/Q 89.8 → 93.3° | – | degraded; the published mixer-gain bench (joint3) not rerun: open |
| pt_lo_mmd (rf) | tt 27 C 3.15 V, 3.03 GHz, N = 50 | 50.00 (pub16, signal R only) | **44.29**, IDD 23.0 → 18.0 mA | ratio within 0.02 of N | **FAIL** (LO-17) |
| | ss 32 C 3.15 V, 2.76 GHz, N = 50 | 50.00 (pub16) | **46.98**, IDD 18.3 → 14.9 mA | same | **FAIL** |
| term_buffer (wired) | extraction | Magic 8.3.623 pilot crashed | extracts on Magic 8.3.678 when `extract all` runs before `ext2sim` (the pilot called ext2sim on a bare .mag); coverage 12/23 routed nets: LOCAL_OUT (113 fF, carries the 16–21 mA return), TOP, BOTTOM are extracted but not written by extresist even at tolerance 0 | – | no bench yet: open |

pll_vreg2 20.8 Ω: located, see the hand cross-check above (not an artefact).

wiredtx8: the s16 chain bench no longer runs as is: the published pad_txpad a16 changed its port list (TERM_TRIM0..3,
DVDD_P/N, DVSS_P/N), so `tx_protected_pad` fails to instantiate ("Too few parameters"). The audit runs use an adapter
(`x/wiredtx8/pad/pad_a16rt_adapter.spice`: a16 R+C typ model, DVDD = VDD, trim code 8, ATB unused) for both views.
Supply-resisted extraction of the published GDS (fc054a24, includes the 2026-11-28 density fill): 45 861 R
(signal-only s16: 16 089), routed coverage 923/943, ground-C check 0.
Sanity deck (40 ns, ss pess. 3.15 V, 3.125 Gb/s): signal-R netlist with the a16 pad: gate 1.94 Vpp, pad 0.596 Vpp, 51.8 mA
(old pad: 0.537 Vpp). Supply-resisted: running (> 6 h).

Chain NF (lna rext view, extpr, tt, LO as delivered): known answer with the published mixers 6.27 dB (published 6.26).
With the R+C rxmix_i / rxmix_q: running. The bench's flat-OTA lookup matches exact node names; for R+C netlists the
driver (`chain_rc.py`) applies the same lookup on base names (atb_vcm.tN, XX6_tail.tN).

## Extraction qualification (veteran audit 2, section A; 2026-11-28 night)

### Recipe, per Magic version
- **Magic 8.3.678** (analog image bd7a702b; every run in this audit).
  - `extresist tolerance` is deprecated and ignored (since 8.3.653).
  - Selection is set by `threshold` (minimum network R, default 10 Ω), `mindelay` (default 1 ps) and `minresist` (minimum
    single R, default 1 Ω: pruned).
  - Diagnostic recipe (`rcx.py`, default since 59bf8503): `extresist threshold 0`, `mindelay 0`, `minresist 0`,
    `simplify off`, `ignore VSUBS` only, then `all`; ext2spice `rthresh 0 cthresh 0 extresist on`, then the fixcap C
    repair from the C-only run of the same GDS.
  - Round 1 used `tolerance 0.001`, which means the defaults applied.
- **Magic 8.3.623** (canary image, not on this machine): not qualified. `extract do resistance` changed in 8.3.597.
  The pad pilot's crash on 8.3.623 came from calling `ext2sim` with no `extract all` before it.

### Suite results (`rc_audit/qual/`)
Structures are generated with KLayout (`gen.py`, GF180 layer numbers) and extracted one cell at a time with the
diagnostic recipe. `run_qual.py` writes `qual.json`; R is terminal to terminal between the A/B labels.

| Structure | Extracted vs hand (R_sq·L/W, R_cut/N, leads) |
|---|---|
| Wires M1–M5, 100 µm × 0.5 / 2 µm | 1.000–1.001 |
| V1 single cut / 2×2 / 4×4 | 1.013 / 1.034 / 1.083 (Magic merges an array into one cut area: up to 8 % high) |
| Full stack M1→M5, 1 / 4 / 16 cuts per level | 1.003 / 1.012 / 1.038 |
| Branched M2 rail, 3 taps | 1.000 (2.913 / 4.038 / 5.163 vs 2.911 / 4.036 / 5.162 Ω) |
| R90 copy; 2-level hierarchy (mirrored) | 1.000 / 1.000 |

**Finding: a net carrying k different port names is written k times** (one copy of the network per port root; every
resistor in parallel k times, so R/k). The suite works around it by keeping the copy rooted at the source port.

The same check on every audited block netlist finds:
- 0 resistors joining two different net names;
- 0 duplicated resistors;
- no "ports electrically shorted" warning in any block log.

So it does not affect the block results.

**Devices: open.**
- The PDK PCell alone (`gencell_makecell nfet_03v3 nf 1/2/4/8`, as `timing/layout_engine.py` calls it) extracts
  per-finger devices with unstrapped gates and diffusions. The generators add the straps, so the bare PCell is not "our
  device".
- Finger topology was therefore checked on real strapped devices instead:
  - pt_termination switch: 40 fingers, gate `dv_b`, 43 gate taps;
  - pll_vreg2 pass device: 140 gate taps on VG.
- On both, no gate tap connects to another gate tap through poly (0 chained), i.e. a star / strap topology.

**Limit of Magic extresist: nets with no source/drain or port driver are not resisted, even with
`extresist force`.**
- Examples:
  - lo_vreg pass gate `XCTL.G2`: 1.47 pF, gates plus a poly resistor;
  - lo_txbuf: 12 gate stubs of ~15 fF;
  - term_buffer: COMP and the bleed-resistor nodes.
- Gate-net R on such nets must come from KLayout (below) or a hand estimate.

### Consistency checks (`consist.py`; `qual/consistency.txt`)
- **R shorted:** every extresist sub-node is merged into its net, and the device multiset (model, terminals, w/l/nf/m,
  resistor and MIM sizes) is compared with the C-only netlist of the same GDS.
  - All 12 audited netlists are identical (termination 142, lo_vreg 707, ctle 260, rxmix_i 986, detect 424, slicer 776,
    pll_vreg2 228, lo_mmd 513, wiredtx8 5375, prescale 98, lo_ext 493, term_buffer 282 devices).
  - 0 cross-net and 0 duplicated resistors.
  - Critical-net coverage is listed per block.
  - Negative control: one device W changed makes it FAIL.
- **Benches do not bypass the network.** No `.global` appears in any audited deck. Supplies connect only at the subckt
  port, which is the label that Magic makes the network root: the top pin for pll_vreg2 VOUT_CDR, the top-edge pin for
  termination TERM_VCM.
- **No double count with the compact model.** The PDK MOS models carry no metal R. Device-internal diffusion R in the
  t-node taps is the extractor's: S/D 6.3 Ω/sq, contact 6.3 Ω/cut.

### Independent cross-check (KLayout R-network extractor; `rc_audit/kx/knet.py`)
- `klayout.pex.RNetExtractor` (KLayout 0.30.9), with the net geometry taken from KLayout LayoutToNetlist, not from Magic.
  - Known answer: a 100 × 0.5 µm M1 wire gives 17.964 Ω (Magic 17.965).
- pt_termination `TERM_VCM`, pin → each contact of the net:
  - KLayout: 1730 taps, metal + vias only, min 45.5, median 61.8, max 74.8 Ω.
  - Magic port → device tap (includes contact and diffusion): min 17.0, median 51.0, max 77.3 Ω.
  - KLayout's taps include the divider-resistor contacts at the far end, which raises its median.
  - Both extractors put the switch path at about 50–60 Ω, against 1.98 Ω C-only: WRX-24 is confirmed by a second
    extractor.
- **Stack check against the shuttle.** KPEX's own gf180mcuD tech (`klayout_pex_protobuf/gf180mcuD_tech.pb.json`) is a
  6-level stack (Metal5 90 mΩ/sq, MetalTop 40). The shuttle is 5LM with Metal5 as the top metal, which the gf180mcuD
  Magic tech gives as 40 mΩ/sq.
  - KPEX's stock tech overstates Metal5 R by 2.25x for our chips. The cross-check therefore uses the Magic / 5LM values.
  - The poly contact also differs: KPEX 5.9 vs Magic 8.0 Ω.
  - The thick-top-metal option (tm9k vs tm11k) of the shuttle is not confirmed here. That is an open item for the
    coordinator / PDK.

### Re-derived verdicts on the qualified recipe
Every block was re-extracted with the diagnostic recipe.

| Block | Resistors legacy → diag | Key-net R, port to tap (legacy / diag) | Verdict |
|---|---|---|---|
| pt_termination | 1482 → 1482 | TERM_VCM 17.0 / 51.0 / 77.3 Ω, identical | FAIL stands (WRX-24) |
| pt_pll_vreg2 | 2284 → 2284 | VOUT_CDR 1.84 / 26.1 / 31.5 Ω, identical | FAIL stands (TIM-38) |
| pt_lo_vreg | 93 362 → 93 362 | VOUT identical | pass with little margin stands; pass gate XCTL.G2 has no R (Magic limit) |
| pt_lo_mmd | 5287 → 5287 | VDD identical | FAIL stands (LO-17) |
| pt_ctle, pt_rxmix_i, pt_rxmix_q | 2607 / 6978 / 6978, same count | – | round-1 numbers stand |
| rfdriver i13 (rf_tx owner) | 18 473 legacy (owner's run) → 18 473 diag | – | owner's R+C verdict stands |
| lo_txbuf (owner's stage GDS) | diag 900 R, 29/41 routed nets | – | 12 unresisted 15 fF gate stubs (Magic limit); owner to compare against their own R+C view |

For these blocks every net with a source/drain or port driver was already over the 10 Ω / 1 ps defaults, so the
diagnostic recipe writes the same networks; only the t-node numbering differs. term_buffer is the block where the
defaults hid nets: LOCAL_OUT, TOP and BOTTOM.

### Broken evidence benches found
- **s13/padr** (`scratch/wired_tx/s13/padr/runs/S16_ssp_3.125_C`): XMUX is instantiated with 51 ports, but
  `s12/layout/out2/wtx_mux8.ext.spice` (2026-11-14) declares 65. Stale; not used by the audit.
- **s16 chain bench (chain13 XPAD)**: it instantiated the 19-port `tx_protected_pad`; the published pad_txpad a16 wrapper
  has 24 ports. Fixed in b0cc00cc: XPAD is now built by port name, TERM_TRIM = code 8 (no default is stated), and
  DVDD_P/N = the bench's VDD rail.

### Stack confirmed; gate-stub nets with the KLayout extractor (2026-11-29)
**Stack.** Precheck agent, from the shuttle's own files:
- wafer.space precheck requires gf180mcuD;
- gf180mcu_fd_pv options give gf180mcuD = 5LM, metal_top 11K;
- open_pdks nodeinfo gives 5 metal layers + 1.1 µm top.

The PDK `sm141064.ngspice` gives `rsh_tm11k` = 40 mΩ/sq typ (31 / 49 at the corners), which equals the Metal5 value the
audit used, both in Magic and in the KLayout checks. The Magic tech also carries 31 and 49 mΩ extraction styles for
corner runs.

**Gate-stub nets** (`kx/kgate.py`: KLayout R network over poly 7.3 Ω/sq, resistor bodies under RES_MK excluded, contacts
8.0 Ω, vias 4.5 Ω, 5LM metals). Each gate region (poly AND COMP) is one port, so the distributed R inside the gate is
NOT included. For a single finger contacted on one side, add Rsh·W/(3·L) on top.

| Net | Driver taken as | Gates | R driver → gate (min / median / max) | All gates driven together |
|---|---|---|---|---|
| lo_vreg `XCTL.G2` (pass gate) | the poly end of its 100 µm ppolyf filter resistor | 288 (103 200 µm²) | 99 / 281 / 323 Ω | 80 Ω |
| lo_txbuf input stubs (12 nets, e.g. `a_13322_46742`: AC-coupled self-biased inverter input) | the net's Metal4 MIM plate | 2 per net (p 24 µm, n 12 µm, L 0.28) | 237–241 / 315–319 / 392–396 Ω | 175–179 Ω |

Not checked by hand yet. For lo_txbuf, the in-gate term of a 24 µm one-side-contacted finger is ≈ 7.3·24/(3·0.28) ≈ 210 Ω,
on top of the values above. The published bench's hand Rg for lo_vreg is 1.4 / 2.2 Ω per unit.

### lo_vreg with the extracted pass-gate R (2026-11-29, coordinator: no LO owner, audit takes it)
**Hand check of XCTL.G2** (KLayout net geometry, `kx/kgate_info.py`):
- **Gates.** 288 gate poly islands, each strapped by its own contacts: 240 have 5 contacts, 48 have 84. There is no
  poly chaining between gates.
- **Interconnect.** M1 → single-cut V1 (53) → M2 → V2 (51) → M3 → V3 (50) → M4 → V4 (6) → M5, over a 400 × 940 µm
  net. The driver is the 100 µm ppolyf filter resistor end at (114.0, 463.6) µm, with 2 contacts.
- **Hand estimate, driver to a far gate:**

  | Path element | Estimate |
  |---|---|
  | 8 single-cut via crossings (up and down), 4.5 Ω each | 36 Ω |
  | M3 trunk (843 µm² over ~940 µm, ≈ 0.9 µm average width) | ≲ 94 Ω end to end |
  | M1 / M2 runs | ~30–50 Ω |
  | 2 driver contacts | 4 Ω |
  | **Total** | **≈ 160–190 Ω to the far gates** |

- **Comparison with KLayout.** KLayout gives 99 / 281 / 323 Ω (min / median / max). That agrees to first order; the
  hand estimate does not resolve the exact routing, so it is a bound, not a match.
- **In-gate R.** 7.3·100/(3·2.7) ≈ 90 Ω per finger, about 0.3 Ω for the parallel set: negligible.
- **Against the bench.** The extracted network is far above the published bench's 1.4 / 2.2 Ω per unit.

**Rerun of the rejection bench** (`lovreg_rc.py rc_g80 rc_g281`): the flat R+C netlist with the 240 pass-device gates
moved behind one series R, 80 Ω (uniform drive) or 281 Ω (median per gate).

| View | 78.125 MHz tt / ss | 156.25 MHz tt / ss | Limit |
|---|---|---|---|
| R+C, gate R ideal (round 1) | 34.2 / 35.8 dB | 25.1 / 26.5 dB | ≥ 33 / ≥ 22 |
| R+C + 80 Ω pass-gate R | 35.5 / 36.9 dB | 25.7 / 26.8 dB | |
| R+C + 281 Ω pass-gate R | 35.8 / 37.1 dB | 25.6 / 26.7 dB | |

**pt_lo_vreg passes LO-11 on the full R+C view including the extracted pass-gate R.** The gate R isolates the gate from
the output slightly and gains about 1.3 dB at 78 MHz. No row filed.

### term_buffer and the chain NF rerun (2026-11-29)
**term_buffer (wired) loaded-DC bench.**
- Setup:
  - Bench: `pads/transmit_loaded_dc.py`, on the Oct-16 fixture `scratch/pad-tx-current-fixture.spice`.
  - The published compact-array `buffer_compensated_flat` is swapped in as a C-only view and as an R+C view (diagnostic
    recipe).
  - Known answer: C-only reproduces the published 3.82 / 5.43 mV.

| Case | C-only | R+C | Limit (spec/analog-architecture.json txpad termination_readiness) | Verdict |
|---|---|---|---|---|
| MAIN | 3.8 mV | 14.8 mV | 16.5 mV | pass, 1.7 mV margin |
| MAIN+POST | 5.4 mV | **25.8 mV** | 16.5 mV | **FAIL** (WTX-12) |

- Limit: the diagnostic recipe resists LOCAL_OUT / TOP / BOTTOM, but COMP and the bleed-resistor nodes remain
  unresisted (Magic: no driver).

**Chain NF** (`chain_rc.py`; LNA rext view, extpr, tt, LO as delivered):

| Mixers | NF DSB | Gain 4 / 6 / 8.5 MHz |
|---|---|---|
| Published C-only | 6.27 dB | 31.1 / 30.5 / 29.7 dB |
| R+C rxmix_i / rxmix_q | 6.27 dB | 28.7 / 27.2 / 25.1 dB |

- NF is unchanged. The chain rows already miss ≤ 4.1 dB in the published evidence (RFR rows).
- Gain falls 2.4 dB at 4 MHz and 4.6 dB at 8.5 MHz: the baseband roll-off moves in. That fits the 32 % lower mixer
  bias current found in round 1.
- No chain gain limit is stated in the rows, so there is no verdict on gain. It goes to the rf_rx chain owner as a
  degraded figure.
- IIP3 has not been rerun.

### KLU default: known answers per deck family (2026-11-29)
| Family | Case | Without KLU | With KLU | Time |
|---|---|---|---|---|
| timing / LO / run_loop / mmd | prescale ext 2.5 GHz /16 | 156.25 MHz, 1.9911 mA | identical | 58 / 59 s (small deck) |
| pll_vreg | dc tt 3.25 V 7 mA | 2.9018859 V | identical | – |
| rf_tx | rfdriver driver deck 0.3 V code 15 | 7.1 dBm, 59.8977 mA | identical | 6.0 / 5.9 s |
| lo_vreg R+C AC (93k R) | ext.one tt | output table | identical (max Δ 1e-3 on dB) | 11 → 5 s |
| wired_tx chain13 (s16 sanity, signal-R netlist, published C-only pad) | 40 ns ss pess. 3.125 Gb/s | TX_RUN 29.47 ns, gate 1.937, pad 0.614 Vpp, 51.8 mA | identical | **2621 → 847 s** |

**Saved-state start (coordinator item c).** ngspice-47 `snsave` / `snload` works: an RC known answer resumed from a
2 µs snapshot matches the full run to 0.6 µV. But a snapshot restores only the same circuit, so it saves time only for
repeat runs of one netlist that share the first ~29 ns (rows that differ after TX_RUN). It cannot carry one netlist's
ring start-up into another netlist's run. Not built further: KLU gives 3.1x on the chain deck with no change to the
bench.

### pt_wiredtx8 supply-resisted sanity (2026-11-29)
Setup:
- Bench: the s16 sanity deck (chain16.sanity, unchanged) with the fixed XPAD and KLU, run through the worktree overlay
  (`/tmp` copy of s13 with this branch's chain13).
- Corner: ss pess. 3.15 V, 3.125 Gb/s.
- Pad: published C-only pad_txpad a16, trim code 8.

| Netlist | TX_RUN | Gate Vpp | Pad Vpp | XE0 Vpp | Current | Run time |
|---|---|---|---|---|---|---|
| s16 fullfix16 (signal R, supplies ideal; old GDS 62e25b01) | 29.47 ns | 1.937 | 0.614 | 3.09 | 51.8 mA | 847 s |
| this audit, supplies resisted (published GDS fc054a24, diag-equivalent recipe) | 30.15 ns | 1.902 | 0.599 | 3.02 | 50.3 mA | 1671 s |

Supply R costs 2.4 % of pad swing and 3 % of current at this point. The supply mesh is not where pt_wiredtx8's
margin goes. Its standards rows (WTX-08) remain unverified on any R+C view. The earlier no-KLU supply-R run was stopped
after this result (it had not finished in 5 h).

### pt_bbfilter_i with full R+C (2026-11-29)
Setup:
- Extraction: 12 628 R, 260/356 routed nets resisted, device identity with the C-only netlist passes.
- Bench: `tb.bbf_ac`, unchanged, at tt 27 C 3.3 V.

| Case | Metric | C-only | R+C | Limit | Verdict |
|---|---|---|---|---|---|
| RX, reset codes | DC gain / peak / peaking | −0.24 / 0.40 / 0.63 dB | −0.31 / 0.80 / **1.11 dB** | peaking ≤ 1 dB | **FAIL** (RFR-17) |
| RX, reset codes | f3 dB | 13.75 MHz | 13.94 MHz | trimmed per part | – |
| PGA −6 | DC gain | −6.15 dB | −6.17 dB | −6 ± 0.5 | pass |
| PGA 42 | DC gain / peaking | 41.62 / 0.09 dB | 40.64 / 0.44 dB | 42 ± 0.5 / ≤ 1 dB | **gain −1.36 dB: miss** |
| all | supply current | 5.22 mA | 3.27 mA (−37 %) | allocation 3.77 | bias point moves |

The PGA top code misses its ±0.5 dB step target; it is listed under RFR-17. The bias currents of bbfilter (−37 %) and rxmix (−32 %)
both fall by about a third once supply R is in, which points at IR in the mirror reference / VSS distribution rather
than at a signal-path effect.

### pt_refbuf with full R+C (2026-11-29)
Setup:
- Extraction: 519 R, 20/20 routed nets resisted, device identity passes.
- Bench: `converters/benches.refbuf_deck`, unchanged, at tt.

| Metric | C-only | R+C | Limit | Verdict |
|---|---|---|---|---|
| VREF settled | 0.99894 V | 0.99897 V | 0.98–1.02 | pass |
| VREF avg under 0.42 mA load | 0.99851 V | 0.99588 V | 0.98–1.02 | pass |
| VREF ripple under 1 mA × 3 ns pulses | 27.0 mV pp | 46.9 mV pp | not specified | degraded |
| quiescent current | 0.553 mA | 0.525 mA | 2 (allocation 3) | pass |

lo_ext joint3 R+C: tt mixer gain 21.36 (C-only) → 21.13 dB. The ss case is still running.

### KLU rule (coordinator, 2026-11-29)
- **Rule.** KLU stays the default. A deck whose operating point fails under KLU is rerun once without it, and the record
  states the solver used.
- **Implementation.** `timing_flow.ngspice` carries the rule: it detects "operating point could not be simulated",
  "Timestep too small" or "Transient op failed", keeps the KLU log as `<name>.klu.log`, reruns without KLU and
  returns `_solver`.
- **Known answers.**
  - Prescale: identical, `_solver` klu.
  - The supply-resisted QVCO deck: OP fails under KLU, and the fallback converges.

### QVCO, pll_ring and lo_ext with supply R (2026-11-29)
**pt_lc_qvco5, RF cell `pt_lc_qvco_rf`.**
- Method:
  - The cell is extracted out of the published composite GDS. The composite itself is refused by rcx.py: IP/IN and QP/QN
    are shorted through the tank spiral, so extresist would multi-count R.
  - Diagnostic recipe, supplies resisted: 17 686 R, against 3 450 in the published rft9f netlist (tolerance 10, VSS /
    VDD_I / VDD_Q ignored).
  - Bench: `run_qvco_r5_ext.extremes`, unchanged, TT, band codes 0 / 15, driver `qvco_rc.py`.
  - Ports are re-ordered to the published order; an earlier run with the extraction's own order had failed.
  - Solver: the supply-resisted deck runs without KLU (KLU rule).

| Netlist | Band 0, VTUNE 3.0 V: f / amp / Q−I / I | Band 15, VTUNE 0.3 V: f / amp / Q−I / I |
|---|---|---|
| Published rft9f (signal R only) | 2.971 GHz / 2.35 V / 80.4° / 17.4 mA | 2.080 GHz / 1.61 V / 83.6° / 18.2 mA |
| Supplies resisted | 2.959 GHz / 2.11 V / 89.3° / 16.0 mA | 2.065 GHz / 1.33 V / 89.2° / 16.4 mA |

- Limits: top ≥ 2.5 GHz, bottom ≤ 2.4 GHz, Q−I 80–100°.
- **Pass.** Range and quadrature hold, and Q−I moves away from the 80° edge. Amplitude falls by 10–17 %.

**pt_pll_ring, 810 MHz closed loop** (run_timing tb_pll_ring, gating case closed_810m, tt). R+C diagnostic recipe:
7 344 R, 236/238 routed nets resisted.

| View | Lock | N | VCTRL | Current | Port phase error max |
|---|---|---|---|---|---|
| C-only | locks | 16.0002 | 1.267 V | 10.5 mA | 13.2° |
| Supplies resisted | locks | 16.0000 | 1.340 V | 9.6 mA | 12.9° |

- **Pass** at tt. The ss / 3.15 V range limit (WRX-06, TIM-35) was not rerun.
- The fix agent separately reports a reference spur from DN–VCTRL coupling (TIM-39).

**pt_lo_ext, published mixer-gain bench** (joint3, extracted mixers snap3).
- Known answer: C-only reproduces the published 21.36 / 20.24 dB.
- With R+C:
  - tt: 21.13 dB, I_VDD 19.1 → 17.9 mA.
  - ss 3.15 V: 19.98 dB, I_VDD 14.7 → 14.0 mA.
- Against the square-LO reference: tt about −1.4 dB (published −1.2), ss −1.76 dB (published −1.5).
- No numeric limit is stated in the row: degraded by about 0.25 dB, no verdict.
