# Veteran Review 2 (Section F) — Review (c): Startup, Brownout, and Reset Recovery Audit (`pt_rf` and `pt_wired`)

Date: 2026-11-29  
Scope: Strictly read-only circuit, extracted-netlist, RTL, assembly-script, SDC, STA, and bring-up audit covering both `pt_rf` and `pt_wired` (no SPICE runs or containers executed).

---

## 0. Executive Summary & Ranked Findings

Both `pt_rf` and `pt_wired` have a sound core "no dead chip" architecture (`pt_por_path` three-way reset release, `pt_reset_seen` guard against unreset strap wake-up, `pt_bgap_interlock`, `isw_*` internal pull-downs, and `core.aosc.enable` now bound and resetting to `0`). However, this audit identified **one branch-merge blocker (P0)** and **four high-severity silicon / board / bring-up defects (P1)** that will either kill POR, violate island isolation on every `pt_wired` boot, cause reset-release chatter on `RESET_N`, or cause first-silicon bring-up to abort / fail LO lock, plus **three medium-severity verification/stability gaps (P2)**.

| Rank | Sev | Chips | Finding | Exact Citation (Branch / Commit / File) | Action Required |
|---|---|---|---|---|---|
| **C-1** | **P0 (Merge Gate)** | both | **INT-38 (`por` `vcap` short to `VSS`) fix is NOT on `main`, and its pre-route guard `abstract_pins.py` is ONLY on `lvs-bb`.** `fpw-18` still shipped with 3 `vss` rects on `vcap`. | `main` (`a504f307`) `kl_abstract.py` missing fix; `fp-plan-code` (`4d5ab2cc`, cherry-pick `9e5edc61`) & `fp-wired` (`bca6f8b0`) have fix, missing `lvs-bb` (`e86b4b51`) `signoff/lvs/abstract_pins.py` | Merge `lvs-bb` `499ccbbd` + `e86b4b51` to `main`, `fp-plan-code`, `fp-wired`; gate final `pt_wired` and `pt_rf` GDS on `abstract_pins.py` PASS + `top_lvs_bb` PASS. |
| **C-2** | **P1 (Silicon Bug)** | `pt_wired` | **`wired_on_ext` algebraically short-circuits 3 of the 4 `island_pgood[0]` switches on `pt_wired`.** `island_on[0]` releases all 48+ wired macro input clamps and external clamps as soon as `isw_wired_tx_a.PG` rises—**2.8–4.5 µs BEFORE `isw_wired_cap` finishes ramping** on every normal boot, and permanently if `isw_wired_cap`/`isw_wired_rx`/`isw_wired_tx_b` fails open. | `fp-wired` (`bca6f8b0`) `wired/chip.conn:100,258-262`; `main` (`a504f307`) `integration/wtx_fallback.py:111`; `macro/reharden` (`d9df596e`) `rtl/pt_digital_macro.sv:319-325`; `analog/island_support/pd2-softstart.json` | Tie `wired_on_ext = VSS` in `wired/chip.conn` (or gate `wired_on_ext` with `island_pgood[0]` in `pt_digital_macro.sv:324` before final macro harden). |
| **C-3** | **P1 (Hardware / Board Hazard)** | both | **`RESET_N` uses a non-Schmitt CMOS input pad (`gf180mcu_fd_io__in_c`) despite driving global async `rst_n` AND directly clocking `por_path.ovr`**, while board rule B49 specifies a 10 kΩ open-drain pull-up (τ ≈ 200–500 ns) and recommends a mechanical push-button. | `main` (`a504f307`) `integration/pt_provider_io.sv:14-15`; `fp-plan-code` (`4d5ab2cc`) `integration/chips/provider_io.py:21,67`; `rtl/pt_por_path.sv:178-183`; `spec/board-requirements.md:23` (B49) | Swap `RESET_N` to `gf180mcu_fd_io__in_s` / Schmitt `bi_24t` if provider ring allows; otherwise amend B49 to mandate an external Schmitt buffer (`< 5 ns` rise/fall) and ban bare mechanical push-buttons on `RESET_N`. |
| **C-4** | **P1 (Circuit Limit / Coverage)** | both | **POR (`gf180mcu_ocd_ip__por`) has NO active discharge path on `vcap` (only `XM12`'s 0.5 µm PMOS drain-bulk diode).** Creates an unprotected brownout "zombie window": zero reset on any dip ≥ 1.5 V, zero reset on 10 µs dips to 1.0 V (`vcap_rec = 1.508 V`), zero reset on falling rails ≥ 1.0 V (6/6 runs), and zero extracted/3.50 V/short-corner-dip brownout evidence. | `main` (`a504f307`) `analog/core_support/por/netlist/schematic/gf180mcu_ocd_ip__por.spice:29-31,109-123`; `layout/gf180mcu_ocd_ip__por.spice:505-523`; `analog/core_support/evidence/core_support_evidence.json` | Treat B1 board supervisor as strictly mandatory for brownout (2.93–3.08 V threshold, ≥ 1 ms pulse, glitch filter). Schedule Bench S-1 (extracted POR short dips + 3.50 V brownout). |
| **C-5** | **P1 (Bring-up Blocker)** | both (`T1`), `pt_rf` (`lo_vreg`) | **Bring-up doc/software defects guaranteed to fail first silicon:** (a) `bring-up.md` T1 rejects `< 1 mA` as "open supply bond / no die", but real reset current with `core.aosc.enable=0` is **0.10–0.35 mA**; (b) `tools/bringup/sequence.py:179` waits **20 µs** before releasing `lo_preset`, but `pt_lo_vreg` (hard-tied `BYP=VSS`) takes **3.73–5.33 ms** extracted to settle `VDD_LO` (266× longer, before adding 1.0–1.3 nF decap!), guaranteeing `vt_runaway` / LO lock failure; (c) `sequence.py` lacks `DIG-09` slow-die clock/trim enforcement, `RESET_STATUS` assertions, and fault/brownout recovery; (d) duplicate board rule ID `B54`. | `macro/reharden` (`d9df596e`) `spec/bring-up.md:134-149,212`; `main` (`a504f307`) `tools/bringup/sequence.py:51-53,120-152,175-179`; `scratch/lo-ap4/vreg2/ext_tran.json`; `spec/board-requirements.md:26,30` | Fix T1 pass window to `0.05–1.5 mA`; increase LO preset wait to `≥ 10 ms` (confirm with Bench S-4); update `sequence.py` with `DIG-09`, `RESET_STATUS` checks, and recovery routines; renumber duplicate `B54`. |
| **C-6** | **P2 (Stability / Coverage)** | both | **Supply-pad RC ESD clamps (`PWR-12`) turn-off depends on decap/ESR that are currently empty placeholders (`PDN-02`).** Stock ring latched into 60 MHz retrigger oscillation (`1.76 A` at 150 µs) on the thin bench (`2.2 nH, 0.1 Ω`); E12 pass (`2.2–4.3 µs` turn-off) assumed 5.5–6.0 nF placeholder decap. Also no brownout-recovery step > 1.5 V on a stiff rail. | `main` (`a504f307`) `scratch/reviews/pads-core/CLAMP.md`; `power/pin-currents` (`a4fb05ad`) `scratch/power-clamp-ilim/results.txt`, `gen.py`, `fixgen.py`; `spec/risk-register.md:24,43` | Re-run `PWR-12` turn-off + timestep/Gear-vs-trap convergence (Vet2 Section D) with real MOS decap tile C/ESR once floorplan arrays are populated (Bench S-5). |
| **C-7** | **P2 (Sequencing / Coverage)** | both | **Stale island soft-start evidence + unguarded `refbuf` during `VBG` overshoot + bandgap brownout dead-state gap + `fc4` 3.15 V margin.** (a) `pd2-softstart.json` tested single `isw_debug` on `rf_tx`/`wired_tx`, not dual `isw_wired` + real decap; (b) `pt_bgap_interlock` does not gate `c_refbuf_en` if `bgap_ena` is toggled live; (c) bandgap startup circuit (`XM5/XM6/XM9/XC1`) has zero partially-charged/brownout-recovery sims; (d) `pt_monitor` (`fc4`) on `pt_wired` closes at `43.8 MHz` at ss 3.15 V K1.24 vs `aosc` `43.3–43.6 MHz` (< 0.5 MHz margin before 3.50 V trim). | `main` (`a504f307`) `analog/island_support/pd2-softstart.json`; `analog/core_support/bandgap/netlist/schematic/gf180mcu_ocd_ip__bandgap.spice:42-57`; `macro/reharden` (`d9df596e`) `rtl/pt_ctl_decode.sv:190`, `scratch/digital-macro-batch/sta/close.txt:25` | Schedule Benches S-2 (bandgap brownout) & S-3 (dual-`isw_wired` + real decap soft-start); add rule "never arm `pt_monitor` before 3.50 V trim on slow dies" and "never toggle `bgap_ena` with `refbuf` active". |
| **C-8** | **Info (Risk Cleanup)** | both | **`AON-01` is stale (fixed in RTL + conn).** `aosc.EN` is bound to `c_aosc_en` in `common.conn:66` and `core.aosc.enable` resets to `0` (`pt_regfile.sv:1876`), matching `analog/timing/README.md:43`. `AON-02` (`aosc` lock state with no kick) remains open in silicon (`aosc.spice:19-40`). | `main` (`a504f307`) & `macro/reharden` (`d9df596e`) `rtl/pt_regfile.sv:1876`; `integration/chips/common.conn:66`; `analog/timing/aosc.spice:19-40`; `spec/risk-register.md:187-188` | Close `AON-01`; document `core.aosc.enable` `0 -> 1` toggle as `AON-02` recovery in `bring-up.md` T5. |

---

## 1. Branches & Commits Audited

| Worktree | Branch | HEAD Commit | Role in Audit |
|---|---|---|---|
| `/home/ubuntu/svalbard` | `main` | `a504f307` | Analog netlists (`por`, `bandgap`, `biasgen`, `isw_*`, `aosc`, `lo_vreg`), evidence JSONs, `pt_provider_io.sv`, `wtx_fallback.py`, `board-requirements.md`, `risk-register.md`, `tools/bringup/` |
| `/home/ubuntu/svalbard-lvsbb` | `lvs-bb` | `e86b4b51` | INT-38 fix (`499ccbbd`), `por_pinup_trace.py`, and pre-route guard `abstract_pins.py` (`e86b4b51`) |
| `/home/ubuntu/svalbard-fp` | `fp-plan-code` | `4d5ab2cc` | `pt_rf` physical assembly (`kl_abstract.py`, `common.py`, `provider_io.py`, `common.conn`, `rf/chip.conn`, `rf/generated/pt_chip.sv`) |
| `/home/ubuntu/svalbard-wired` | `fp-wired` | `bca6f8b0` | `pt_wired` physical assembly (`kl_abstract.py`, `wired/chip.conn`, `wired/generated/pt_chip.sv`) |
| `/home/ubuntu/svalbard-macro` | `macro/reharden` | `d9df596e` | Batched digital macro RTL (`pt_digital_macro.sv`, `pt_por_path.sv`, `pt_ctl_decode.sv`, `pt_host_link.sv`, `pt_boundary.sv`, `pt_wtx_ctl.sv`, `pt_vreg_seq.sv`, `pt_monitor.sv`, `pt_regfile.sv`), `pt_digital_macro.sdc`, `bring-up.md` Section 6a (`DIG-09`), STA logs (`table.txt`, `close.txt`) |
| `/home/ubuntu/svalbard/.claude/worktrees/power-pincur` | `power/pin-currents` | `883958b6` | `PWR-12` clamp turn-off study (`a4fb05ad`, `scratch/power-clamp-ilim/`), `VDD_LO` 1.0–1.3 nF decap sizing (`ad4ed458`, `883958b6`) |

---

## 2. POR Circuit (`gf180mcu_ocd_ip__por`) & INT-38 Fix Verification

### 2.1 INT-38 Root Cause & Branch Merge Status (Finding C-1)

In `gf180mcu_ocd_ip__por`, the 7.2 pF timing capacitor `XC1` (`cap_mim_2f0_m4m5_noshield`, `m=36`) has its bottom plate on `Metal4` (`vss`) and top plate (`FuseTop`, layer `75/0`) connected via `Via4` (`41/0`) to `Metal5` (`vcap`), which then drops to a `Metal4` edge strap (`x = 54.4..181.0 µm, y = 0.4..1.7 µm`, adjacent to the real `vss` edge strap at `y = -2.2..-0.8 µm`).

- **Bug:** `integration/assembly/kl_abstract.py`'s `PIN_UP` trace (`common.py:208`, `PIN_UP = {'por': ('vdd3v3', 'vss')}`) connected `Metal4 <-> Via4 <-> Metal5` unconditionally. Thus tracing `vss` from `Metal1` stepped from the MIM bottom plates (`Metal4`) straight through the top-plate `Via4` cuts into `Metal5` (`vcap`) and out onto `vcap`'s `Metal4` strap, publishing 3 `vcap` rectangles as `vss` LEF pins. The PDN VSS hook then shorted `vcap` to ground (`fpw-18`, top `x ≈ 1498.3–1499.8 µm`, killing the on-chip POR permanently).
- **Fix verification (`lvs-bb` `499ccbbd`):** `kl_abstract.py:231-236` subtracts `FuseTop (75/0)` from `VMetal5` (`lay['VMetal5'] = lay['VMetal5'] - ft_`), reducing traced `vss` `Metal4` area from `5774` to `5387 µm²` while keeping the true `vss` strap (`integration/signoff/lvs/por_pinup_trace.py`).
- **Pre-route guard (`lvs-bb` `e86b4b51`):** `integration/signoff/lvs/abstract_pins.py` extracts every block GDS by net (properly splitting `Via4` into `v4m = v4 & ft` and `v4s = v4 - ft`) and verifies that every LEF pin rect overlaps only metal of its own net. Selftest confirmed `fpw-18` `por.lef` FAILS (3 `vss` rects on `vcap`), while `plan-rf20` (built with `499ccbbd`) PASSES across all 61 masters.
- **CRITICAL MERGE GAP:**
  - `main` (`a504f307`): `kl_abstract.py` **DOES NOT HAVE** the `VMetal5_nomim` fix (only the MIMTM.1 obstruction at line 169) and **DOES NOT HAVE** `por_pinup_trace.py` or `abstract_pins.py`.
  - `fp-plan-code` (`4d5ab2cc`, via `9e5edc61`) and `fp-wired` (`bca6f8b0`, via `9e5edc61`/`acafbe14`): **HAVE** the `kl_abstract.py` fix, **DO NOT HAVE** `abstract_pins.py`.
  - Any `pt_wired` GDS built prior to `acafbe14` (including `fpw-18`) has `vcap` shorted to `VSS`. Both chips must be rebuilt after merging `499ccbbd` + `e86b4b51` and must pass `abstract_pins.py` + `top_lvs_bb`.

### 2.2 `vcap` Topology & Discharge Mechanism (Finding C-4)

Direct inspection of `analog/core_support/por/netlist/schematic/gf180mcu_ocd_ip__por.spice:29-31,109-123` and `layout/gf180mcu_ocd_ip__por.spice:505-523` (`main` `a504f307`) confirms every physical element attached to `vcap` (`por_3v3_schmitt_inv_0/in`):

1. `XC1 vcap vss cap_mim_2f0_m4m5_noshield c_width=10e-6 c_length=10e-6 m=36` (7.2 pF MIM capacitor to `vss`).
2. `x2 vdd3v3 vcap por_unbuf vss por_3v3_schmitt_inv` — connects **only** to pure MOS gates (`XM1`, `XM2`, `XM3`, `XM4`; zero diffusion).
3. `XM12 vcap pb1 p2 vdd3v3 pfet_03v3 L=0.28u W=0.5u nf=1` — trickle-charging PMOS (~0.4 nA average, < 50 pA near trip point per `always-on-audit.md:63-71`) whose P+ drain sits in an N-well tied to `vdd3v3`.

**There is NO NMOS discharge transistor and NO bleeder resistor to `vss` on `vcap`.**  
Consequently:
- When `vdd3v3` falls from `3.3/3.5 V` to `V_dip`, `vcap` can discharge **only** once `vcap > V_dip + V_fwd` (~`V_dip + 0.5–0.6 V`) by forward-biasing `XM12`'s tiny `0.5 µm`-wide P+/N-well drain-bulk diode into `vdd3v3`, followed by very slow subthreshold/reverse PMOS leakage down toward `V_dip`.
- Once `vdd3v3 = 0 V` and `vcap` drops below ~`0.45 V`, the diode turns off completely and `vcap` stays partially charged for seconds (`0.250 V` still trapped after `1.0 s` at `0 V` at `ss/0 °C`).
- Note also a physical modeling caveat: forward-biasing `XM12`'s P+ drain into the N-well (`vdd3v3`) forms a parasitic vertical PNP (P+ drain / N-well / P-sub) to `vss`, which is not captured in BSIM4 MOS models (it aids discharge slightly during fast collapses, at the cost of tiny local substrate hole injection—negligible energy for 7.2 pF: `Q ≈ 24 pC`).

### 2.3 Quantitative Startup, Brownout, and Power-Cycle Behavior

Data audited directly from `analog/core_support/evidence/core_support_evidence.json` (`main` `a504f307`) and `scratch/reviews/always-on-audit.md`:

| Scenario | Evidence Source & Netlist | Measured Behavior | Verdict / Gap |
|---|---|---|---|
| **Cold start `0 → 3.15/3.35 V` (`100 µs`)** | `por.function_window_pex` (13 pts, extracted R+C) | Clean single release **32.8–48.6 ms** after VDD 90% (+5.2–5.5% vs schematic); `1.9–3.6 µA` post-release. | **PASS** (sf/fs ramps `34.2–50.9 ms` in `always-on-audit.md:46`; res×MIM corners `25–73 ms`, `51.0 ms` at `ss/32 °C/3.5 V` in `core_support/README.md:51`). |
| **Fast/medium ramps `0 → 3.63 V` (`1 µs – 10 ms`)** | `por.safety_ramps_3v63` (schematic only, tt/ss/ff × 0/27/85 °C) | Clean reset on all 36 runs; release **34.0–55.1 ms** after ramp start, `VDD = 3.63 V`. | **PASS** (schematic only; note board rule B52 bans `< 12 µs` due to `PWR-12` clamps). |
| **Slow ramps `0 → 3.63 V` (`100 ms`, `1 s`)** | `por.safety_ramps_3v63` (schematic only) | **`100 ms`:** premature release at `VDD = 1.36 V` (ff/85 °C), `1.64 V` (ff/27), `1.80 V` (ff/0), `2.06–2.55 V` (tt), `2.91–3.48 V` (ss). **`1 s`:** **NO RESET** at ff (0/27/85 °C) and tt/85 °C; unusable release at `1.05–1.55 V` (tt/0-27, ss). | **FAIL without B1 supervisor** (`PWR-02`). Digital macro 5 V cells are non-functional at 1.0–1.5 V. |
| **Brownout dips `3.3 → Vdip → 3.3 V` (`10 µs` edges)** | `por.brownout_dips` (40 runs, schematic only, `3.3 V` only) | **`Vdip ≥ 1.5 V` (10 µs–100 ms):** **0/16 resets** (`vcap_rec = 1.50–1.65 V`). **`Vdip = 1.0 V, tdip = 10 µs` (tt/27):** **NO RESET** (`vcap_rec = 1.5079 V`, `hold = 0`). **`Vdip = 1.0 V, tdip = 1 ms`:** resets (`vcap_rec = 1.02–1.14 V`, `hold = 17.0–24.5 ms`). **`Vdip ≤ 0.5 V`:** resets (`hold = 19.3–39.1 ms`). | **ZOMBIE WINDOW CONFIRMED:** Dips to `1.0–1.5 V` (or brief `10 µs` dips to `1.0 V`) corrupt 5 V-cell flip-flops without re-arming POR. **Gaps:** No `tdip < 1 ms` runs at `ss/0` or `ff/85`; zero extracted runs; zero `3.50 V` or `3.63 V` brownout runs; zero `sf/fs` runs. |
| **Falling rail `3.3 → 0 V` (`1 ms`, `100 ms`)** | `por.falling_rail` (6 runs, schematic only) | **`0/6` assert reset while `VDD ≥ 1.0 V`** (`vcap` tracks `VDD + ~0.5 V` on the way down). | **FAIL without B1 supervisor.** Chip runs unreset through undervoltage collapse until dead. |
| **Power cycle `3.3 → 0 → 3.3 V` (`toff = 100 µs – 1 s`)** | `por.repeated_ramps` (15 runs, schematic only, `3.3 V`) | Resets every time (`hold = 28.4–40.1 ms`), despite residual `vcap_rec = 0.533 V` (tt, 100 µs) and `0.250 V` (ss/0, 1 s). | **PASS** for full 0 V cycles (schematic only; untested from `3.50 V` or `toff = 1–10 µs`). |
| **Leakage sensitivity on `vcap`** | `always-on-audit.md:56-71` (RERAN) | `≥ 200 pA` (ss/85/3.15), `≥ 300 pA` (tt/27, ss/0), `≥ 400 pA` (ff/85/3.63) holds `porb = 0` forever. `50 pA` stretches release `39.5 → 177 ms`. | High defect sensitivity; mitigated by `POR_BYPASS` strap + `pt_por_path` keyed override. No Monte Carlo on `0.5/0.28 µm` trickle mirror (`XM4/5/7/8/11/12`). |

**Key takeaway:** Without the board supervisor **B1** (`spec/board-requirements.md:18`), a non-monotonic ramp or brief brownout dip to `1.0–1.8 V` can corrupt `pt_regfile` flip-flops (potentially enabling random island switches or analog blocks while `pt_reset_seen` retains `8'hA5`) with **zero POR assertion**. B1 (threshold inside supply window, e.g. 2.93–3.08 V, glitch-immune, ≥ 1 ms hold) is mandatory, not a backup.

---

## 3. `POR_BYPASS` Strap, `RESET_N` Release, Keyed Override, & Macro Reset Tree

### 3.1 `POR_BYPASS` Strap & `INT-34` Verification

- **Connectivity (`common.conn:59-60`, `provider_io.py:83-84`, `fp-plan-code` `4d5ab2cc`, `fp-wired` `bca6f8b0`):** `pad_por_bypass` (`gf180mcu_fd_io__in_c`) is bound at east `io_bidir_16` with `PAD~POR_BYPASS`, `Y>por_bypass`, `PU~VSS`, `PD~VDD`.
- **INT-34 layout tie fix:** `integration/assembly/common.py:186` explicitly lists `PAD_DIRECT_TIE = {'rf': {('io_bidir_16', 'PD'), ('io_bidir_16', 'PU')}, 'wired': {('io_bidir_16', 'PD'), ('io_bidir_16', 'PU')}}`, drawing the PD/PU ties directly to the PDN straps, and `integration/assembly/check_padsup.py:90` extracts every drawn provider tie (specifically hardened after `fpw-8` left `io_bidir_16.PD` open).
- **Electrical margin (`scratch/reviews/pads-core/STRAP.md`):** Pull-down is `105–157 kΩ` (`2.55–3.82 µA` at `0.4 V`, `6.87–10.4 µA` to flip `Y`). On `≥ 10 µs` ramps (required by B52), `Y` never glitches even at pessimistic `0.2 pF` pad capacitance. On illegal `1–3 µs` ramps with `0.2 pF`, `Y` glitches `28–77 ns`, masked by `RESET_N = 0` per B49.

### 3.2 `RESET_N` Missing Schmitt Trigger Hazard (Finding C-3)

Direct audit of **both** RTL and physical pad-ring binding reveals a critical inconsistency:

- **SPI inputs (`pt_provider_io.sv:23-25`, `provider_io.py:68-70`):** `SPI_SCLK`, `SPI_CS_N`, and `SPI_MOSI` all instantiate `gf180mcu_fd_io__bi_24t` with **`CS = 1` (Schmitt trigger enabled)** and hard-tied idle pulls (`SCLK` PD, `CS_N` PU, `MOSI` PD).
- **`RESET_N` (`pt_provider_io.sv:14-15`, `provider_io.py:21,67`):** Instantiates **`gf180mcu_fd_io__in_c`** (plain CMOS input, **zero hysteresis**, threshold `0.99–1.27 V` per `STRAP.md`), with `PU = VSS, PD = VDD`.
- **Why this is dangerous:**
  1. In `rtl/pt_por_path.sv:178-183`, `reset_n_pad` feeds **both** the combinational global `rst_n` tree for all ~63k flops **and** directly drives the **clock pin** of the `ovr` rescue flop (`always @(posedge reset_n_pad or negedge oclr_n)`). Hazard H8 (`pt_por_path.sv:114-122`) explicitly notes that a `RESET_N` runt produces a partial reset across the chip.
  2. Board rule **B49** (`spec/board-requirements.md:23`) instructs wire-ANDing an open-drain supervisor and host GPIO with a **10 kΩ pull-up** to VDD and recommends a **mechanical push-button**. Into `20–50 pF` of board/probe/switch capacitance, `10 kΩ` yields `τ = 200–500 ns` (`10–90%` rise `0.44–1.1 µs`), and a mechanical button bounces for milliseconds. On a non-Schmitt CMOS pad (`in_c`), a microsecond-scale edge or contact bounce can chatter across the `1.1 V` threshold, injecting partial-reset runts into `pt_regfile`/`pt_reset_seen` and false rising clock edges into `por_path.ovr`.
- **Recommendation:** If the provider ring template permits replacing `in_c` with `gf180mcu_fd_io__in_s` (or `bi_24t` with `CS=1, IE=1, OE=0, PD=1`) on `RESET_N`, do so before tapeout. If the ring is frozen with `in_c`, amend **B49** to require a dedicated external Schmitt-trigger buffer (`< 5 ns` rise/fall) between the wire-AND / supervisor / debounced button and the `RESET_N` pin.

### 3.3 `PWR-13`, `pt_por_path`, `pt_reset_seen`, and `pt_spi` Audit

- **`pt_por_path.sv` (`main` `a504f307` and `macro/reharden` `d9df596e` — identical):**
  - Implements `rst_n = reset_n_pad & (por_n | por_bypass | (ovr & key == 16'hC3A5))` with `(* keep_hierarchy *)`.
  - Correctly resolves Review P1/P2 (`scratch/reviews/por-path-review/REPORT.md`): mixed 8-one/8-zero `16'hC3A5` key defeats uniform wake-up states and all-high SPI bus states; `idle = spi_cs_n & ~spi_mosi` clears all 17 flops asynchronously; `oclr_n` clears `ovr` whenever `RESET_N = 0` and `SCLK = 0` (preventing H7 release runts).
  - SDC (`integration/pt_digital_macro.sdc:993-1007` on `macro/reharden`) correctly cuts `por_path*key* -> */RN, */SETN` while keeping `key[i] -> key[i+1]` hold checks and `pt_spi` `count` CS_N recovery/removal checks timed.
  - `RESET_STATUS` (`0x0D`, `pt_regfile.sv:1441-1447,3201`): `por_flag` (b0) is set asynchronously by `!por_n` alone (survives `RESET_N`, W1C), `rst_flag` (b1) by `!rst_n` (W1C), and b4:b2 read live `{por_masked, ovr_armed, por_bypass}`.
- **`PWR-13` & `pt_reset_seen` (`rtl/pt_ctl_decode.sv:371-386`, `pt_digital_macro.sv:313,322-323,389-390,411-415`):**
  - `pt_reset_seen` (8 kept `D=Q` flops asynchronously loaded to `8'hA5` by `!rst_n`, clocked by `spi_sclk`) gates `island_en`, `ion`, `analog_cfg`, `debug_cfg`, `atb*`, `rx_en_*`, `clk_obs_oe`, `dbg_obs*_oe`, and `c_bgap_ena` / `c_biasgen_ena` / `c_aosc_en`.
  - Under the `PWR-13` violation (`por_bypass = 1` + `RESET_N` high from 0 V + no reset pulse), random wake-up has a `1/256` probability of matching `8'hA5` (residual risk — hence B49 remains mandatory whenever `por_bypass` is fitted).
- **`pt_spi.sv` (`main` & `macro/reharden` — identical):**
  - Structural fix DT-11 (`wr_q` flop set on 32nd rising `SCLK`, cleared on next rising `SCLK`; only `count` reset asynchronously by `CS_N`) eliminates the `CS_N`-vs-commit runt race.
  - Remaining residual (`por-path-review/REPORT.md` S1): `wr_q` remains `1` after the 32nd falling edge until the next rising `SCLK` edge; a spurious idle `SCLK` runt would double-commit a `COMMIT` frame. Mitigated by Schmitt on `SPI_SCLK` (`CS=1`) and B50 (`1 kΩ` pull-down, no `SCLK` edges while `CS_N` high, dedicated SPI bus).

### 3.4 Complete Clock-Domain Reset-Release Audit (`macro/reharden` `d9df596e`)

| Clock Domain | RTL Modules | Reset Topology | Clock State at Cold `rst_n` Release | Assessment & Edge Cases |
|---|---|---|---|---|
| `spi_sclk` (≤ 5 MHz) | `pt_spi`, `pt_regfile`, `pt_bgap_interlock`, `pt_reset_seen` | **Raw async `rst_n`** (async-assert, async-deassert) | Stopped (B50: `CS_N=1`, `SCLK=0`) | **PASS under B50.** `+30.8/+32.6 ns` recovery/setup margin at ss 3.15 V K1.20 (`pdn02-boot-path-2026-11-28.md:88`). Must keep `SCLK` idle low across `RESET_N` rise. |
| `hword` (≤ 156.25 MHz) | `pt_host_rate_clock` (`pt_host_link.sv:547-605`) | **Raw async `rst_n`** | Stopped (`pll` island off -> `iso_host_clk = 0`) | **PASS.** Even if `host_word_clk` is running during warm reset, `hold_n` stays `0` for `≥ 4 ce` ticks (16 `hword` cycles), cleanly masking `div` startup phase. `DIG-08a` (`ce` 1-in-4 multicycle) closes `hword` at `+0.76/+0.40 ns` (125 MHz, ss 3.15 V K1.24) and `+0.31/+0.09 ns` (156.25 MHz, ss 3.50 V K1.19). |
| `hddr` (hword / {1,2,4}) | `pt_host_link`, `pt_d2h_gearbox`, `pt_host_divider` | **2-flop sync-deassert** (`drs[1:0]` + kept replicas `drs_c`, `drs_g`, `drs_ng`) | Stopped (`host_rst_n = rst_n & rate_hold_n`) | **PASS.** Stays cleanly asserted while clock is stopped; `+18.9/+19.5 ns` recovery at K1.20 div4 (`pdn02-boot-path-2026-11-28.md:87`). Falling-edge `nrst_n` formally verified insensitive to ±1 half-cycle release. |
| `hcore` (hddr / 2) | `pt_host_link`, `pt_core`, `pt_quad_link_*` | **2-flop sync-deassert** (`crs[1:0]` + `core_rel_n` + `pt_enable_release e0` + `rr_{tx,rx,col,gm}`) | Stopped | **PASS.** In `mem_capture`/`mem_play` fallback (`pt_digital.sv:154`), `core_reset_n` cleanly bypasses `core_rst_n` to `rst_n` so SPI memory mode works without `host_word_clk`. |
| `h2d_clk` (external FPGA) | `pt_h2d_gearbox`, `pt_monitor.in_div` | **2-flop sync-deassert** (`hrs[1:0] -> hr_n`) on all FIFO/control; raw `rst_n` on pin data regs & `in_div` | **May be RUNNING** (FPGA active) | **PASS.** Safe even with live `H2D_CLK` during `RESET_N` rise: control/pointers release synchronously on `hr_n`; raw-reset pin capture regs & `in_div` divider are insensitive to release edge. |
| `ref_clk` (≤ 100 MHz; ≤ 75 MHz slow die) | `pt_vreg_seq`, `pt_wtx_ctl`, `pt_wrx_ctl`, `pt_monitor` watchdog, `pt_lo_vtguard`, `pt_freq_count` | **Raw async `rst_n`** (`pt_wtx_ctl` uses `s_ron`/`s_ok` reset syncs for `ring_arst_n`/`ser_arst_n`) | Stopped (`c_rx_ref_en` resets to `0`, `pt_regfile.sv:1925`) | **PASS at reset; note stopped-clock behavior:** On warm `RESET_N`, `c_rx_ref_en` drops async to `0`, stopping `ref_clk` before release. When `REF_IN` is absent (e.g., `pt_rf` external-LO mode where `c_rx_ref_en` is forced `0`), `pt_vreg_seq` stays at `rdy_tx = rdy_rx = 0` (regulated rings cannot start; bypass works via `tx_bypass \| rdy_tx`), `pt_lo_vtguard` does not clock, and `pt_monitor`'s `mon_clk` watchdog is blind (`pt_monitor.sv:53-57`). |
| `mon_clk` (`aosc` ~48 MHz or `hcore/2`) | `pt_monitor`, `aosc_dv` | **Raw async `rst_n`** | Stopped (`core.aosc.enable` resets to `0`, `pt_regfile.sv:1876`) | **PASS at reset; CAUTION at ss 3.15 V:** `aosc` is off at boot (resolved since `always-on-audit.md`). However, on `pt_wired` at `ss 3.15 V K1.24`, `fc4` closes at only **`43.8 MHz`** (`close.txt:25`) vs `aosc` `43.3–43.6 MHz` (< 0.5 MHz margin). Do not arm `pt_monitor` before 3.50 V trim on slow dies. |
| `wire_tx_clk` (≤ 62.5 MHz) | `pt_wtx_ctl`, `pt_usb`, `pt_core`, `pt_digital`, DIG-03 turnaround (`pt_digital_macro.sv:833`) | `pt_wtx_ctl`: 2-flop `w_rel`; `pt_usb`: 5-flop `trs`; `pt_core`: `e3` + CDC FIFO syncs; DIG-03 `ta_*`: raw `rst_n` | Stopped (`island_on[0] = 0`) | **PASS.** Clock is clamped off at reset; `pt_wtx_ctl` holds `SER_EN = 0` until sequenced launch. |
| `wire_rx_wstb` / `wrx` | `pt_wrx_gear`, `pt_wrx_ctl`, `pt_wrx_lane`, `pt_core` | **2-flop sync-deassert** (`grs` -> 12 kept replicas `gr[11:0]`, `DIG-08c`) | Stopped (`island_on[0] = 0`) | **PASS.** `DIG-08c` (`pt_boundary.sv:91-94`) replicates the second synchronizer stage into 12 slices (fixing the `-1.49 ns` `wgear.g_rn` recovery miss; `wstb` now closes at `148.2 MHz` at ss 3.50 V K1.19, `close.txt:16`). |
| `rf_tx_clk` / `rf_rx_clk` (≤ 80 / 50 MHz) | `pt_adc_merge`, `pt_interp2x`, `pt_rf_out_reg`, `pt_startup_guard` (`RFT-07`), `pt_core` | `pt_core`: `pt_enable_release e4/e5` + CDC FIFO; `pt_startup_guard` (`cec32ad8`) & `pt_adc_merge`: raw `arst_n = rst_n & en` | Stopped (`island_on[2/4] = 0`) | **MINOR NOTE:** When `c_rfdriver_en` (SCLK) rises while `rf_tx_clk_c` is live (normal TX bring-up), `pt_startup_guard` (`pt_digital_macro.sv:863-869`, SDC line 703) releases `cnt[8:0]` asynchronously; because `cnt[8:1]` all have `D = 0` at `cnt = 0`, only `cnt[0]` sees `D = 1` (at worst 255 vs 256 cycles = `3.19` vs `3.20 µs`, benign). Same for `pt_adc_merge.seen[2:0]` (`pt_boundary.sv:13-22`: at worst 3 vs 4 cycles before `valid`). |
| `ct_wclk` | `pt_det_clk` (`pt_boundary.sv:27-34`) | **2-flop sync-deassert** (`dr[1:0]`) | Stopped (`island_on[2] = 0`) | **PASS.** |

---

## 4. Bandgap (`MOD-17`), Master Bias Startup, and Always-On Infrastructure

### 4.1 Root Cause of Bandgap `71 µA` Off-Current and `3.18–3.53 V` Enable Overshoot

Tracing `analog/core_support/bandgap/netlist/schematic/gf180mcu_ocd_ip__bandgap.spice:13-79,190-301` (`main` `a504f307`) explains both `MOD-17` anomalies from first principles:

1. **Why `ena = 0` draws `71 µA` (`always-on-audit.md` F4):** When `ena = 0`, `XM21` inside `se_folded_cascode_p` (line 230) shuts off opamp `xamp` (leaving `gate` undriven by `xamp`), and `XM25/26/27` inside `se_folded_cascode_np_ab` (lines 289-293) tri-state the class-AB output buffer `x3` (so `pt_bias_vref`'s `240 kΩ` passive divider pulls external `VBG` to `0 V`). However, **the startup circuit (`XM2/XM3/XM5/XM6/XM9`, lines 48-57) is NOT gated by `ena`!** With `xamp` off, `XM3` pulls `gate` low, turning `XM1` and `XM8` (`pfet_03v3 W=4u L=0.5u m=2`) fully on, driving **`71 µA`** through `bg_res` and PNPs `XQ1`/`XQ3` and pinning internal `vbg_unbuf` near `VDD`.
2. **Why `VBG` spikes to `3.18–3.53 V` for `3.7 µs` when `ena` rises (`MOD-17` / F5):** The instant `ena` rises `0 → 1`, the fast class-AB buffer `x3` enables and immediately copies the rail-high `vbg_unbuf` (`3.18 V` tt/3.3 V, `3.41 V` ss/3.5 V, `3.53 V` ff/85 °C/3.63 V) onto `VBG`, while the 250 nA folded-cascode `xamp` takes `3.7 µs` (above `1.3 V`; `10 µs` to settle to `1.212 V`) to charge `XC3` (`2 × 22 × 22 µm²` MIM ≈ `1.9 pF`) on `gate` back up to regulation.
3. **Downstream consumer exposure:**
   - `biasgen.vbg` (3.3 V gate), `pt_bias_vref` (`VREF0 = 5/6 VBG` -> `2.65–2.94 V` on `refbuf.VREF0`, 3.3 V gate), `atb0/1_leaf55` (open at reset), and on `pt_rf`, `lo_vreg.VREF` (`rf/chip.conn:201`, which passes through a `1.0 MΩ × ~15 pF` internal RC filter, `τ ≈ 15 µs`, `lo_vreg.spice:54-67`, attenuating the 3.7 µs spike). All nodes tolerate `3.53 V < 3.63 V` without oxide damage.
   - **Interlock check (`pt_bgap_interlock`, `rtl/pt_ctl_decode.sv:354-361`):** Holds `c_biasgen_ref_sel_vbg` and all five `c_bias_dist_en_*` at `0` for **256 SCLK cycles** (`51.2 µs` at 5 MHz max SCLK, well beyond `10 µs`). Because SCLK only runs during SPI transfers, bring-up must clock `≥ 256` SCLKs (9 transactions, `PWR-14` / B54).
   - **Remaining gap (Finding C-7b):** `c_refbuf_en` (`rtl/pt_ctl_decode.sv:190`) is **not** gated by `bg_ok`, and `pt_regfile.sv` has no commit rule forbidding `bgap_ena` `0 → 1` while `conv` + `refbuf` are active. Safe in normal bring-up (`bring-up.md` step 4 before step 5), but re-toggling `bgap_ena` while `refbuf` is running would drive `VREF_CONV` to ~`2.7–2.9 V` for `3.7 µs`.

### 4.2 Bandgap & Biasgen Partially-Charged Startup Vulnerability (Finding C-7c)

In `bandgap_unbuffered` (`gf180mcu_ocd_ip__bandgap.spice:42,50-57`), startup node `vs2` is tied to `XC1` (`22 × 22 µm²` ≈ `0.97 pF` to `dvss`), diode PMOS `XM5` to `dvdd`, and **cutoff PMOS `XM6`** (`d=dvss, g=dvdd, s=vs2, b=vs2`, where `Vgs = dvdd - vs2 ≥ 0`).
- On a cold `0 → VDD` ramp, `XC1` holds `vs2` low briefly, generating a strong startup pulse through `XM9` -> `vs1` -> `XM3`.
- On a **partially-charged brownout recovery** (e.g. `VDD` dips to `1.0–1.5 V` and rises back slowly with `XC1` still charged near `VDD - |Vthp|`), `XM6` conducts only subthreshold leakage (pA–nA at 0 °C), making exit from a zero-current state slow or fragile if `bgap_ena` is toggled during recovery.
- **Coverage gap:** `core_support_evidence.json` (`bandgap.startup_safe_range` 28 runs, `biasgen.startup` 33 runs) ONLY tested ramps starting from `0 V` with enables tied high. **Zero partially-charged or brownout-recovery runs exist** for bandgap or biasgen (Bench S-2).

### 4.3 `aosc` Always-On Oscillator Status (`AON-01` & `AON-02`)

- **`AON-01` resolved in RTL and conn (stale risk row):** `integration/chips/common.conn:65-66` binds `aosc.EN = c_aosc_en` on both chips, and `rtl/pt_regfile.sv:1876,3764` (`main` `a504f307` and `macro/reharden` `d9df596e`) resets `core.aosc.enable` to **`0`**, matching `analog/timing/README.md:43`. The old `always-on-audit.md` F2 floating-gate / `0.56–1.79 mA` reset issue is closed; `spec/risk-register.md:187` should be updated/closed.
- **`AON-02` still open in silicon (`analog/timing/aosc.spice:19-40`):** The two-capacitor SR-latch relaxation oscillator still has a stable lock state (`ATB_X` and `XB` both high -> `DA = DB = 0` -> `Q = QB = 1`, `NA = NB = 0`, `CLK = VDD`, `12 pA`, no kick). While never entered in 29 simulated startup/brownout cases (`always-on-audit.md:195-201`), a power-rail glitch could theoretically enter it; **toggling `core.aosc.enable = 0 → 1`** forces `XL1` (`Q = 1`) and discharges both capacitors through `XDA`/`XDB`, guaranteeing recovery.

---

## 5. Island Sequencer, Power-Up/Down Ordering, `lo_vreg` Settling, & `DIG-08`/`DIG-09`

### 5.1 CRITICAL SILICON BUG: `wired_on_ext` Short-Circuits `island_pgood[0]` on `pt_wired` (Finding C-2)

Tracing `pt_wired` across `integration/chips/wired/chip.conn:95-104,258-262` (`fp-wired` `bca6f8b0` & `main` `a504f307`), `integration/wtx_fallback.py:111`, and `rtl/pt_digital_macro.sv:319-325` (`main` & `macro/reharden` `d9df596e`):

1. `pt_wired` enables four power switches on one group bit `island_en[0]`: `isw_wired_rx`, `isw_wired_cap`, `isw_wired_tx_a`, and `isw_wired_tx_b`.
2. `isw_wired_tx_a` drives `ISO_wired_tx = NAND(island_en[0], s_pg_wired_tx)` into `wtx_fallback_control.ISO_wired`.
3. Inside `wtx_fallback_control`, core-VDD inverter `Xwire_on` (`wtx_fallback.py:111`) drives `WIRED_ON` (`wired_on_ext`) = `~ISO_wired_tx` = **`island_en[0] & s_pg_wired_tx`**.
4. Inside `pt_digital_macro.sv:319-325`:
   ```verilog
   island_pgood[0] = s_pg_wired_rx & s_pg_wired_cap & s_pg_wired_tx & s_pg_wired_tx_b;
   ion[0]          = island_en[0] & (island_pgood[0] | pgood_override[0]);
   island_on[0]    = ion[0] | (wired_on_ext & ON_WIRED);
   island_off[0]   = ~island_on[0];
   ```
   Substituting `wired_on_ext = island_en[0] & s_pg_wired_tx`, the OR reduces identically to:
   $$\text{island\_on}[0] = \text{island\_en}[0] \land \bigl(\text{s\_pg\_wired\_tx} \lor \text{pgood\_override}[0]\bigr)$$
   **`s_pg_wired_rx`, `s_pg_wired_cap`, and `s_pg_wired_tx_b` are completely bypassed** for `island_on[0]` and `island_off[0]`!

5. **Triggers on EVERY normal power-up of `pt_wired`:** In `analog/island_support/pd2-softstart.json` (`group_wired_rx_wired_cap_wired_tx_tt_27`), with `EN` rising at `20.0 µs`:
   - `pg_wired_rx` = `22.88 µs` (`+2.88 µs`)
   - `pg_wired_tx` = **`22.95 µs` (`+2.95 µs`)**
   - `pg_wired_cap` = **`25.75 µs` (`+5.75 µs`; `+8.40 µs` at `ss/32 °C`)**
   - Moreover, `RAIL_wired_tx` now has **two parallel `isw_wired` switches** (`wired_tx_a` + `wired_tx_b`), making `s_pg_wired_tx` assert even faster relative to single-switch `isw_wired_cap`!
   - Therefore, for **2.8–4.5 µs on every boot**, `island_on[0]` goes `1` and `island_off[0]` goes `0` while `RAIL_wired_cap` is still ramping through mid-rail, **prematurely releasing all 48+ macro input clamps** (`iso_wire_rx_word[19:0]`, `iso_wire_rx_edge[19:0]`, `iso_wire_rx_wstb`, `iso_s_wired[6:0]`) and external clamps (`iso_cdr_up/dn`, `iso_wmon`) onto mid-rail/glitching `pt_wrx_cap` outputs and enabling `term_buffer` (`wired/chip.conn:243`).
   - Worse, if `isw_wired_cap`, `isw_wired_rx`, or `isw_wired_tx_b` fails open permanently (or droops during a fault), `wired_on_ext` holds `island_on[0] = 1` indefinitely, defeating the CB8-6 4-switch `island_pgood[0]` interlock and exposing the always-on macro and `pll`/`debug` islands to unpowered `wired_rx`/`wired_cap` nets.
6. **Clean fix:** Tie `wired_on_ext = VSS` in `wired/chip.conn` (leaving `wtx_fallback_control.WIRED_ON>-`), OR gate `wired_on_ext` with `island_pgood[0]` in `pt_digital_macro.sv:324` on `macro/reharden`. (`wtx_fallback_control.WIRED_ON` is still used internally inside `wtx_fallback_control` for `WTX_FORCE_SELECTED` on `atb0_leaf22`; it does not need to override the macro's `island_on[0]`.)

### 5.2 Island Switch Default-Off, Sequencing Order, and Stale Soft-Start Coverage

- **Default-off during VDD ramp:** Every `isw_*` has an internal weak pull-down `MENPD` (`nfet_03v3 W=0.42u L=20u`, gate=`VDD`; `analog/island_support/design.py:168`) plus active rail discharge `MDIS` (`ENB = ~EN`). Even with `EN` floating before macro outputs are valid, `VISL ≤ 0.32 V` on 1–100 µs ramps and `0.34–0.35 V` on slow ramps at `ff/85 °C` (`always-on-audit.md` F8; `ISL-04`), returning to `< 1 mV`.
- **Turn-on order:** `island_en[k] 0 → 1` -> soft-start ramps `RAIL_*` (`1.1–4.8 µs` 10–90%) -> `isw_*.PG` rises (`2.2–8.4 µs`) -> `island_on[k] 0 → 1` releases clamps and enables analog blocks. (Holds on all groups **except** `pt_wired` group 0 due to C-2!) Note: `island_on[k]` is combinational from `s_pg_*` with no hysteresis/debounce beyond the skewed inverter `MPG1P/N` inside `isw_*`; no `PG` chatter was observed in `pd2-softstart.json`, though heavy real decap hasn't been re-checked.
- **Turn-off & fault order:** On `island_en 1 → 0` or `rst_n 1 → 0`, `island_on` drops and `island_off` rises on the **same edge** as `island_en` (no multi-cycle hardware delay), **but isolation wins the physical race**: `iso_clamp` isolates in `< 6 ns` (`island_support/README.md`) while `RAIL_*` discharges over `0.3–3.3 µs` via `MDIS`. Note that `fault` from `pt_monitor` (`pt_regfile.sv:740-925`) forces all transmit/injection blocks off/muted (`rfdriver`, `txmix`, `txsum`, `dac_hold_zero`, `wiredtx`, `txpad`, `usb_*`, `bb_tap`), **leaving islands powered** so SPI diagnostics and fault recovery (`monitor.reset.clear_fault` `1 → 0`) work without re-sequencing supplies.
- **Stale soft-start evidence (Finding C-7a):** `analog/island_support/pd2-softstart.json` (2026-11-13) still simulated **single `isw_debug`** for `rf_tx` (`26.3 mA`, `80–400 pF`) and `wired_tx` (`37.5 mA`, `50–250 pF`), whereas both chips now instantiate **dual parallel `isw_wired`** (`85.6–91.7 mA` on `pt_rf`, `105–131 mA` on `pt_wired`), and none of the runs reflect the real MOS decap tile capacitance being added per `PDN-02` (Bench S-3).

### 5.3 `pt_lo_vreg` 3.73–5.33 ms Start-Up Time vs `20 µs` Bring-Up Wait (Finding C-5b)

Direct netlist & evidence audit on `pt_rf`:
- `analog/timing/lo_vreg.spice:69-145,188-244` (`main` `a504f307`):
  - Output pass gate `G2` is driven through **25 × 100 kΩ = 2.5 MΩ** (`XRF20..24`) into **48 × 40×20 µm² `cap_nmos_03v3_b`** (`38,400 µm²`, `C_G2 ≈ 180 pF`) -> **`τ_G2 ≈ 450 µs`**.
  - Pre-regulator gate `G1` is driven through **25 × 100 kΩ = 2.5 MΩ** (`XRF10..24`) into **32 × 40×20 µm² `cap_nmos_03v3_b`** (`C_G1 ≈ 120 pF`) -> **`τ_G1 ≈ 300 µs`**.
  - When `EN = 0`, `XMPD1` pulls `X` to `VSS` and `XMPD2` pulls `G1` to `VSS`.
- `integration/chips/rf/chip.conn:200-203`: `lo_vreg.BYP = VSS` (hard-tied regulated; no bypass).
- `scratch/lo-ap4/vreg2/ext_tran.json`: Extracted `pt_lo_vreg` start-up to 1% is **`3.729 ms` (tt, `X4_tt_en_t6_ext`)** and **`5.327 ms` (ss/3.15 V, `X3_ss_ramp1m_3.15_t1`)** — and that was **before** adding the new **`1.0–1.3 nF` `VDD_LO` on-die decap** (`power/pin-currents` `883958b6`)!
- `rtl/pt_ctl_decode.sv:213-218`: `c_lo_vreg_en`, `c_qvco_en`, `c_lo_mmd_en`, `c_lo_pfdcp_en`, and `c_lo_vtdet_en` all assert **simultaneously** on `lo_synth_en` (unlike `pll_vreg2`, which has the `50 µs` `pt_vreg_seq` sequencer).
- `tools/bringup/sequence.py:175-179`: Enables `rfpll.state = 2` with `lo_preset = 1`, waits only **`20 µs`** (`('wait', 20)`), and immediately sets `lo_preset = 0`!
- **Result:** At `20 µs`, `VDD_LO` is still near `0 V` (only ~4% of `τ_G2`), the QVCO is dead, and releasing `lo_preset = 0` lets `lo_pfdcp` slam `VTUNE` to the rail while `VDD_LO` ramps over the next `3.7–5.3+ ms`, tripping `pt_lo_vtguard` (`vt_runaway` after 64 REF cycles = `1.28 µs` at 50 MHz). **Fix:** Hold `lo_preset = 1` for **`≥ 10 ms`** after enabling `rfpll.state = 2` (and verify `pt_lo_vreg` startup + QVCO startup into `1.3 nF` `VDD_LO` decap in Bench S-4).

### 5.4 `DIG-08` / `DIG-09` Interaction with Startup & Recovery (`macro/reharden` `d9df596e`)

From `scratch/digital-macro-batch/sta/table.txt` and `close.txt` (batch re-hardened macro with `DIG-08a/b/c` fixes):
- **Boot domains (`sclk`, `hword`, `hcore`, `h2d`):**
  - `sclk`: `> +30 ns` margin everywhere.
  - `hword` (`pt_host_rate_clock`): fails at 156.25 MHz ss 3.15 V K1.24 (`-0.84 ns` wired / `-1.20 ns` rf), **passes** at `125 MHz` (`8 ns`: **`+0.76 ns` wired / `+0.40 ns` rf**) and **passes** at 156.25 MHz ss 3.50 V K1.19 (**`+0.31 ns` wired / `+0.09 ns` rf**).
- **Island sequencers (`ref`) & wired RX gear (`wstb`):**
  - `ref` (`pt_wtx_ctl`, `pt_vreg_seq`, `pt_tx_pad_sequence`): at ss 3.50 V K1.19 still misses 100 MHz (`-3.19 ns` wired -> closes at **`75.8 MHz`**; `-1.17 ns` rf -> closes at **`89.5 MHz`**); at ss 3.15 V K1.24 closes at **`61.9 MHz` wired / `73.7 MHz` rf**. Thus `DIG-09` (`bring-up.md` Section 6a) caps slow dies at **`REF_IN ≤ 75 MHz`** after 3.50 V trim (and `≤ 60 MHz` before trim—note `bring-up.md:53` already uses `25 MHz` on `pt_wired` and `50 MHz` on `pt_rf`, both safe!).
  - `wstb` (`pt_wrx_gear`): `DIG-08c` cut recovery TNS sharply (`-0.75 ns` at 166.7 MHz ss 3.50 V K1.19 -> closes at **`148.2 MHz`**, matching `DIG-09`'s `wtx/wrx ≤ 60 MHz` / `2.4 Gb/s` cap on slow dies).
- **Monitor domain (`fc4`, `pt_monitor` on `aosc`) — NEW FINDING (C-7d):**
  - At `ss 3.15 V K1.24`, `pt_wired` `fc4` closes at **`43.8 MHz`** (`22.83 ns`, `close.txt:25`), whereas `aosc` runs at **`43.3–43.6 MHz`** at ss 3.15 V—leaving **< 0.5 MHz (~0.25 ns) margin** before trim! At `ss 3.50 V K1.19`, `fc4` closes at **`53.8 MHz`** (`pt_wired`) / **`61.9 MHz`** (`pt_rf`) vs `42.7 MHz` `aosc` (ample margin). Add to `bring-up.md` Section 6a: **never arm `pt_monitor` on `aosc` before setting the 3.50 V trim on a slow die.**

---

## 6. Supply-Pad RC ESD Clamps (`PWR-12`) & Startup / Recovery Interaction

Audited from `scratch/reviews/pads-core/CLAMP.md` (`main` `a504f307`) and `scratch/power-clamp-ilim/{gen.py,fixgen.py,results.txt}` (`power/pin-currents` `a4fb05ad`):

- **Trigger mechanism:** 22 provider supply cells (`8 dvdd + 10 dvss + 4 cor`), each with a `360 kΩ` poly × MOS-cap RC timer (`τ = 1.14 µs` ff, `1.58 µs` tt, `2.09 µs` ss / `res_ss+moscap_ss`) driving a 4 mm 6 V NMOS shunt (~1 A per cell).
- **Firing slew threshold:** Worst corner `sf/85 °C` (`res_ss + moscap_ss`) fires fully at `3.0 µs` (`0.84 A/cell`) and partly at `3.5 µs` (`0.64 A/cell`, `1.04 V/µs`); clean at `4.0 µs` (`0.91 V/µs`). At the `3.50 V` trim, even `tt/27 °C` fires at `2 µs` (`0.88 A/cell`). Board rule **B52** (`dV/dt ≤ 0.3 V/µs` everywhere on any rise -> `≥ 12 µs` for 3.63 V) provides ~`3×` slew margin.
- **Current-limited regulator startup (`a4fb05ad`):** With `I_lim = 0.5–2 A` into `10 µF` carrier + `8 µF` COB, even without regulator soft-start (`false_*`, `1 µs` target step), slew is `≤ 0.11 V/µs` and clamps never fire (`ipk ≤ 0.72 mA`, `t_on = 0`).
- **Retrigger oscillation & `PDN-02` placeholder decap dependency (Finding C-6):**
  - Under forced false trigger (hot-plug onto live carrier rail, `8.5–10.6 A` peak):
    - On the thin-damping bench (`2.2 nH`, `5.4 nF / 0.1 Ω ESR`) at `ff/85 °C/3.63 V` slow-RC and `I_lim = 2 A` (`hot_ffslow_i2`), the stock ring **never turns off**: it enters a **60 MHz retrigger oscillation** (`vdd_end = 3.146 V`, `i_end = 1.76 A`, `t_on = 148.9 µs` over the entire `150 µs` sim) because the timer node hovers near `1.5 V` average and re-triggers every ring cycle (`fixgen.py:7`). Raising die ESR to `0.5 Ω` (`hot_ffslow_i2_rdie0.5`) or lowering `I_lim` to `1.5 A` eliminated the oscillation (`t_last_on = 2.75 µs`).
    - On the E12-fitted network (`0.40–0.55 nH`, `5.5–6.0 nF / 54–76 mΩ`), `e12_ffslow_i2/i3` turned off cleanly in `2.2–4.3 µs`.
  - **CRITICAL CROSS-DEPENDENCY:** Per `spec/risk-register.md:24` (`PDN-02`, 2026-11-29), the E12 `5.5–6.0 nF` die capacitance counted **empty placeholder decap cells** (`decap_tile`/`decap_bank`/`decap_fix`). Until real MOS decap arrays are populated and their actual extracted C and ESR are re-simulated in `PWR-12` (along with the Veteran Review 2 Section D timestep/Gear-vs-trap convergence check), the claim that the 60 MHz clamp lockup is merely a "bench artifact" is **provisional**.
- **Brownout recovery & trimmer step gap:** `CLAMP.md` Stage S only verified `100 ns` steps of `0.2–1.5 V` (`≤ 0.3 mA`, safe). `power-clamp-ilim` `brown_ffslow_i2` (`3.3 → 0.3 → 3.63 V`) was slew-limited by `I_lim = 2 A` into `18 µF` (`t_v90 = 29.5 µs`). Steps `> 1.5 V` on a stiff rail (e.g. `1.0 → 3.50 V` in `1–3 µs`) and abrupt `3.30 → 3.50 V` trimmer glitch steps remain untested; B52 ("trimmer must not step the rail") must be strictly enforced.
- **Interaction with POR:** If a false trigger occurs during startup on a current-limited rail (`hot_ffslow_i2` collapses `VDD` below `1.5 V` during conduction), POR re-arms cleanly if the clamp turns off (`2–4 µs`), **unless** the ring latches into the 60 MHz oscillation (`VDD` oscillating around `3.15 V` at `1.76 A` thermal runaway).

---

## 7. Bring-Up Spec, Board Rules, and Software (`tools/bringup/`) Cross-Check

Cross-checking `spec/bring-up.md` (`macro/reharden` `d9df596e` vs `main` `a504f307`), `spec/board-requirements.md` (`main` `a504f307`), and `tools/bringup/sequence.py` (`main` `a504f307`):

| Check | Spec / Software State | Hardware Reality | Discrepancy / Risk |
|---|---|---|---|
| **T1 Reset Current (`bring-up.md:212`)** | Pass: **`1–15 mA`** (`< 1 mA: open supply bond or no die`), citing `4.62 mA` stopped budget. | With `RESET_N` low and `core.aosc.enable = 0` (`pt_regfile.sv:1876`): `core_bias` `91–132 µA` + `POR` `2.65–4.25 µA` + `aosc` `3.6 pA` + `isw` off `0.02–1.5 µA` + pads/macro `~5–135 µA` = **`0.10–0.18 mA` (tt/27 °C), `0.23–0.35 mA` (ff/85 °C/3.63 V)**. | **CRITICAL FALSE ABORT (C-5a):** Every healthy die draws `< 1 mA` and fails T1! Fix pass band to **`0.05–1.5 mA`** (fault `> 3 mA`, open `< 20 µA`). |
| **LO Preset Wait (`sequence.py:175-179`)** | `('wait', 20)` (**20 µs**) after enabling `rfpll.state = 2` before `lo_preset = 0`. | `pt_lo_vreg` (`BYP=VSS`) extracted `t_on_1pct = 3.73 ms` (tt) to **`5.33 ms`** (ss), before 1.0–1.3 nF `VDD_LO` decap. | **GUARANTEED FAIL (C-5b):** 266× too short -> `VDD_LO ≈ 0 V`, trips `vt_runaway`. Fix to **`≥ 10 ms`** (confirm via Bench S-4). |
| **Section 6a `DIG-09` Merge & `sequence.py`** | `bring-up.md` Section 6a exists only on `macro/reharden` (`d9df596e`), not `main`. `sequence.py` logs `supply_setpoint` (line 102) but never applies trim or enforces `host_word_clk ≤ 125 MHz` / `REF_IN ≤ 75 MHz` / `div2` in `host_link()` or `mode()`. | Slow dies fail `hword` at 156.25 MHz before trim (`-0.84/-1.20 ns`) and fail `ref` > 75 MHz / `fc4` on `aosc` at 3.15 V. | **GAP (C-5c):** Merge `bring-up.md` 6a to `main`; wire trim-apply + slow-die clock/rate limits into `sequence.py`. |
| **`RESET_STATUS` Verification (`sequence.py:51-53`)** | `bring-up.md:28-30` requires verifying `b0 = 1`, `b2 = 0`, clearing `0x0003`, pulsing `RESET_N`, and checking `b1` alone. `sequence.py:52` only prints `A_RESET` without assertions or the `RESET_N`-only check. | A dead/stuck POR or floating `POR_BYPASS` strap would go undetected by `sequence.py`. | **GAP (C-5c):** Add strict `RESET_STATUS` assertions and `RESET_N`-only test to `sequence.py`. |
| **Fault / Brownout / `aosc` Recovery** | `bring-up.md` and `sequence.py` contain **no** post-brownout or post-fault recovery procedure. | Recovery requires: (1) poll `RESET_STATUS.rst_flag` (b1) and `FAULT_STATUS` (`0x0B`), (2) after any reset/brownout re-run bias + 256-SCLK interlock (B54) before islands, (3) clear monitor fault via `monitor.reset.clear_fault` `1 → 0`, (4) if `aosc` reads `0 Hz` (`AON-02`), toggle `core.aosc.enable` `0 → 1`. | **GAP (C-5c):** Add a dedicated "Fault & Brownout Recovery" section to `bring-up.md` and helper function in `sequence.py`. |
| **Duplicate Board Rule `B54`** | `spec/board-requirements.md:26` = bias 256-SCLK interlock; `:30` = 100BASE-TX magnetics centre tap. | Ambiguous rule citation across docs. | **DOC DEFECT (C-5d):** Renumber line 30 to `B55`. |
| **Island Turn-On Wait (`sequence.py:80`, `bring-up.md:75`)** | Waits `20 µs` after enabling each island group before reading `0x0A` / `switch_pg`. | `pd2-softstart.json` max `EN → PG` is `8.4 µs` (single switch). | **PASS** today (~2.4× margin), but re-verify against real MOS decap arrays (Bench S-3). |

---

## 8. Recommended Targeted SPICE Benches (For Coordinator-B Scheduling)

Per the 2-job compute limit, **no SPICE was executed here**. Below are the 5 highest-value, bounded SPICE benches recommended for coordinator-B to schedule (prioritized by silicon risk):

| Bench ID | Priority | Target Netlist & Corners | Exact Stimulus | Pass / Fail Criterion |
|---|---|---|---|---|
| **S-1 (POR Extracted Brownout & 3.50 V)** | **P1** | Extracted R+C `gf180mcu_ocd_ip__por` (`layout_pex.spice`) + `ss/0`, `ss/85`, `tt/27`, `ff/85`, `sf/85`, `fs/85` | (a) Cold start `0 → 3.50 V` (`100 µs`), wait `100 ms`, dip to `{0.5, 1.0, 1.5} V` for `tdip = {10 µs, 100 µs, 1 ms}` (`10 µs` edges), recover to `3.50 V`; (b) power cycle `3.50 → 0 → 3.50 V` with `toff = {10 µs, 100 µs}`. | Record exact `(Vdip, tdip)` boundary where `porb` fails to re-arm across corners; confirms B1 supervisor threshold + minimum pulse width spec. |
| **S-2 (Bandgap & Biasgen Partially-Charged Recovery)** | **P1** | Extracted `pt_core_bias` (`always-on-audit/bias/pt_core_bias.spice`), `ss/0/3.15`, `tt/27/3.30`, `ss/32/3.50`, `ff/85/3.63` | Cold start to VDD with `ena=1`, dip VDD to `{0.5, 1.0, 1.5} V` for `{10 µs, 1 ms}` (leaving `XC1`/`vs2` partially charged), recover in `{10 µs, 10 ms}` with (i) `ena` held `1`, and (ii) `ena` pulsed `0 → 1` at recovery. | `vbg` settles within `1.20–1.225 V` and `ROOT_REF` / `idac2` recover to nominal without zero-current deadlock (`t_settle ≤ 50 µs`); log `VBG` peak. |
| **S-3 (Dual-`isw_wired` + Real MOS Decap Soft-Start & `wired_on_ext` Skew)** | **P1** | Extracted `isw_wired` (×2 parallel on `rf_tx` & `wired_tx`), `isw_wired` (`wired_cap`), `isw_debug` (`wired_rx`), `isw_conv` (`lo`), with real MOS decap tile C/ESR (`pd2_softstart.py` updated), `ss/32/3.15`, `tt/27/3.30`, `ff/22/3.50` | Enable `rf` group (`rf_rx + 2×rf_tx + lod + lo`) and `wired` group (`wired_rx + wired_cap + 2×wired_tx`) on one edge; record `t_pg` of every switch and ring undershoot. | Ring undershoot `≤ 20 mV`, peak current `≤ 1.1×` load, all `t_pg < 20 µs` (`bring-up.md` wait), and quantify `t_pg(wired_cap) - t_pg(wired_tx)` skew (confirming C-2). |
| **S-4 (`pt_lo_vreg` Start-Up into `1.0–1.3 nF` `VDD_LO` Decap + QVCO)** | **P1 (`pt_rf`)** | Extracted `pt_lo_vreg` (`analog/timing/generated/lo_vreg.ext.spice`) + `1.3 nF` (`0.3 Ω` ESR) on `VOUT` + `25 mA` QVCO load (`BYP=0, TRIM=0`), `ss/32/3.15`, `ss/32/3.50`, `tt/27/3.30`, `ff/22/3.35` | Step `EN` `0 → VDD` with load enabled simultaneously (matching `lo_synth_en`), run `15 ms`. | Measure `t_on_1pct` and overshoot (`0 mV` required); verify `t_on_1pct < 10 ms` to set the exact `lo_preset` hold time in `bring-up.md` / `sequence.py`. |
| **S-5 (`PWR-12` Clamp Turn-Off + Solver Convergence on Real Decap)** | **P2** | `scratch/power-clamp-ilim/hot_ffslow_i2.sp` updated with real MOS decap C/ESR (post-`PDN-02` array fix) + `dt_max = {5 ns, 1 ns, 0.2 ns}`, `reltol = {1e-3, 1e-4}`, `method = {gear, trap}`; plus brownout step `1.0 → 3.50 V` in `{1, 3, 10} µs` | Forced hot-plug trigger at `I_lim = {1.5, 2.0, 3.0} A` + stiff brownout recovery steps (`ff/85/3.63` slow-RC and `sf/85/3.63` slow-RC). | Verify clamp turns off monotonically (`i_end < 10 µA`, `t_last_on < 10 µs`) across both Gear and trap with converged timestep (Vet2 Section D) and confirm `1.0 → 3.50 V` safe slew. |

---

## 9. Proposed Risk-Register Rows & Updates

For coordinator-B / risk-register owner review (not edited in `spec/risk-register.md` per read-only scope):

| ID | Action | Score | Chip | Risk Description | Owner | Status | Proposed Mitigation |
|---|---|---|---|---|---|---|---|
| **INT-38** | **Update** | **25** | both | `por` `vcap` shorted to `VSS` via `kl_abstract.py` `PIN_UP` tracing `Via4` over `FuseTop`. Fix (`499ccbbd`) is on `lvs-bb`, `fp-plan-code` (`9e5edc61`), `fp-wired` (`acafbe14`), **not yet on `main`**; guard `abstract_pins.py` (`e86b4b51`) is **only on `lvs-bb`**. `fpw-18` still carries the short. | assembly, signoff | demanded-mitigation | Merge `499ccbbd` + `e86b4b51` to `main`, `fp-plan-code`, `fp-wired`; gate final GDS of both chips on `abstract_pins.py` PASS + `top_lvs_bb` PASS. |
| **ISL-05** | **NEW** | **16** | `wired` | `wired_on_ext` (`wtx_fallback_control.WIRED_ON = island_en[0] & s_pg_wired_tx`) is ORed directly into `island_on[0]` (`pt_digital_macro.sv:324`), short-circuiting `s_pg_wired_rx`, `s_pg_wired_cap`, and `s_pg_wired_tx_b`. Releases all 48+ wired isolation clamps 2.8–4.5 µs before `RAIL_wired_cap` ramps on every boot, and permanently if `isw_wired_cap`/`wired_rx`/`wired_tx_b` fails open. | digital, assembly | demanded-mitigation | Tie `wired_on_ext = VSS` in `wired/chip.conn` (or gate `wired_on_ext` with `island_pgood[0]` in `pt_digital_macro.sv:324` on `macro/reharden`). |
| **PAD-16** | **NEW** | **12** | both | `RESET_N` uses non-Schmitt CMOS pad `gf180mcu_fd_io__in_c` (`pt_provider_io.sv:14`, `provider_io.py:67`) while driving global async `rst_n` and clocking `por_path.ovr` (`pt_por_path.sv:178`); conflicts with B49's 10 kΩ pull-up (τ ≈ 200–500 ns) and recommended push-button (chatter -> partial reset / false `ovr` edges). | pads, board | demanded-mitigation | Swap `RESET_N` to `in_s` (or Schmitt `bi_24t`) if ring allows; otherwise amend B49 to mandate an external Schmitt buffer (`< 5 ns` edge) and ban bare mechanical push-buttons on `RESET_N`. |
| **BRU-01** | **NEW** | **12** | both | Bring-up spec/software blockers: (1) `bring-up.md` T1 rejects `< 1 mA` as open bond, false-failing every healthy die (`0.10–0.35 mA` actual reset current with `aosc=0`); (2) `tools/bringup/sequence.py:179` waits `20 µs` before releasing `lo_preset`, vs `3.73–5.33 ms` extracted `pt_lo_vreg` start-up (guaranteed `vt_runaway` on `pt_rf`); (3) `sequence.py` lacks `DIG-09` slow-die rules, `RESET_STATUS` assertions, and fault/brownout recovery; (4) duplicate `B54` rule ID in `board-requirements.md`. | bring-up, board | demanded-mitigation | Update T1 pass window to `0.05–1.5 mA`; raise LO preset wait to `≥ 10 ms` (confirm via S-4); add `DIG-09` / `RESET_STATUS` / recovery routines to `sequence.py` and `bring-up.md`; renumber duplicate `B54` to `B55`. |
| **PWR-02** | **Update** | **12** | both | Add: POR `vcap` has no active NMOS/resistor discharge path (only `XM12` 0.5 µm PMOS drain-bulk diode) -> brownout zombie window (no reset on dips `≥ 1.5 V`, no reset on `10 µs` dips to `1.0 V` with `vcap_rec = 1.508 V`, no reset on falling rail `≥ 1.0 V`); brownout evidence is schematic-only, `3.3 V`-only, and lacks `< 1 ms` cross-corner dips. | core_support, board | demanded-mitigation | Board supervisor B1 mandatory for brownout (2.93–3.08 V, ≥ 1 ms); run Bench S-1 (extracted + 3.50 V short dips). |
| **PWR-12** | **Update** | **16** | both | Add: E12 turn-off pass (`2.2–4.3 µs`) used placeholder decap arrays (`PDN-02`); 60 MHz retrigger lockup (`1.76 A` at 150 µs on thin bench `hot_ffslow_i2`) must be re-checked with real MOS decap C/ESR and timestep/Gear-vs-trap convergence (Vet2 Section D), plus `> 1.5 V` brownout recovery steps. | pads, power, board | demanded-mitigation | Keep B52 (`≤ 0.3 V/µs`, soft-start, no trimmer step, no hot-plug); schedule Bench S-5 once real decap arrays are in place. |
| **MOD-17** | **Update** | **12** | both | Add: `pt_bgap_interlock` protects `biasgen`/`dist_en` from the `3.18–3.53 V` `VBG` overshoot, but does not gate `c_refbuf_en` if `bgap_ena` is toggled with `conv` active; bandgap startup (`XM5/XM6/XM9/XC1`) has zero partially-charged/brownout-recovery simulations. | core_support, bring-up | open | Document rule "never toggle `bgap_ena` while `refbuf` is enabled"; schedule Bench S-2 (bandgap/biasgen brownout recovery). |
| **DIG-08 / DIG-09** | **Update** | **16** | both | Add: on `macro/reharden` (`d9df596e`), `pt_wired` `fc4` (`pt_monitor` on `aosc`) closes at `43.8 MHz` at `ss 3.15 V K1.24` (`close.txt:25`) vs `43.3–43.6 MHz` `aosc` (< 0.5 MHz margin before 3.50 V trim; `53.8 MHz` after trim). | digital, bring-up | demanded-mitigation | Add rule to `bring-up.md` 6a: do not arm `pt_monitor` on `aosc` before setting 3.50 V trim on slow dies; merge `bring-up.md` 6a to `main`. |
| **AON-01** | **Close** | **6** | both | `aosc.EN` is bound (`common.conn:66`) and `core.aosc.enable` resets to `0` (`pt_regfile.sv:1876`), matching `analog/timing/README.md:43`. | timing, digital | **closed** | Verified in `main` (`a504f307`) and `macro/reharden` (`d9df596e`). Keep `AON-02` open with `enable 0→1` recovery rule in `bring-up.md` T5. |
