## Summary for bring-up (`pt_wired` v0 — `fpw-32`, `fp-wired 817bb1cb`)

**Mandatory bring-up and board rules** (`spec/bring-up.md`, `spec/board-requirements.md`, `tools/bringup/sequence.py`):
- **Boot over SPI first; keep `host_word_clk ≤ 120 MHz` until the die is trimmed** (`DIG-08/09`).
- **Slow dies run at the `3.50 V` supply trim and are capped at `2.4 Gb/s` line rate** (`60 MHz` quarter-rate word clock, `debug.host_link.rate = div2`; `DIG-09`; user rule: slow dies may be derated). Do not arm `pt_monitor` on `aosc` before setting the `3.50 V` trim on a slow die.
- **Use the separate, keyed `pt_wired` test board (`BP-5a`).** Never cross-mate a `pt_wired` COB carrier onto a `pt_rf` test board (extra `VDD` contacts `27, 47, 50` and `VSS` contacts `12, 13, 15, 17, 26, 57`).
- **Fit the test-board USB 2.0 HS OVP/isolation switch (`B46`) and TMDS powered-off isolation switch (`B9`)** (`PP-03`, `B53`). Enforce `B52` supply slew `≤ 0.3 V/µs` (no hot-plug).

**v0-specific assembly, macro, and silicon errata (`fpw-32`, `fp-wired 817bb1cb`):**
1. **Core decap arrays (`PDN-02`, `PDN-15`):** `fpw-32` adds `a0a6633c`'s decap edge `Via3` hookup to connect the decap arrays; **possible residual opens — verify in LVS** (until LVS confirms full hookup, treat as-built core decap conservatively).
2. **Router items (`fpw-32`):** Any residual router items triaged on `fpw-32` are accepted for v0 (exact count/summary recorded in the `fpw-32` signoff report upon release).
3. **`wired_on_ext` tied to `VSS`:** The power-good AND gate (`4e63a44e`) is not in the v0 digital macro, so `wired_on_ext` is hard-tied to `VSS` and the external `WIRED_ON` fallback enable is open/disabled in v0.
4. **Round-4 RTL safety fixes absent from the v0 digital macro (`52a4db75`):** `PP-02`, `PP-04`, `PP-05`, `PP-07`, `PP-08`, `PP-10a`, and `refvcm` always-on are **not** in the v0 macro. Software and bring-up scripts **must** enforce them explicitly:
   - **`PP-07` (critical):** Clamp `idac2_source ≤ 16` in software (`31` scales all analog biases 3.1×).
   - **`refvcm` always-on:** Enable `refvcm` explicitly before activating analog blocks that rely on `VCM`.
   - **`PP-02` / `PP-10a`:** Keep `txpad term_trim` at `0` until termination is requested, and zero `post` polarity whenever `POST` is off.
   - **`PP-04` / `PP-05`:** Power islands strictly in order (`debug → pll → wired`, `≥ 20 µs` dwell, checking `ISLAND_STATUS` and `status.health.switch_pg`) and select ATB codes only for powered islands with a leaf present on `pt_wired`.
   - **`PP-08`:** `rf_tx_clk_out` gating (RF-only; absent in macro).
5. **Serializer deterministic jitter (`PDN-15`):** **`0.16 UI`** on the pessimistic `tt` supply network and **`0.249 UI`** on slow dies at `2.4 Gb/s` (against the `0.15 UI` limit).
6. **High-current pins on router hooks (`PDN-13`):** Some high-current block pins — including **`wordclk_rx` `VSS` (`2.4 mA` on a `0.56 µm` hook, `fp-wired 817bb1cb`)**, `slicer` `VSS`, and `rx_aux_clk` `VSS` — remain on router hooks rather than supply plates; full plate-code coverage is queued for a later revision.
7. **Slow-die line-rate cap (`DIG-09`):** Slow dies are capped at `2.4 Gb/s` (3.0–3.24 Gb/s modes require a typical or fast die).
8. **Other major open block deficiencies (in table below):** CDR closed loop unproven on extracted `pt_cdr` r13 (`WRX-01`; FPGA oversampling and `AUX_CLK` forwarded clock are the fallbacks), CTLE gain collapse with its real load (`WRX-20`, `−8.0 dB tt / −9.6 dB ss`), `term_buffer` `MAIN+POST` R+C reference error (`WTX-12`, `25.8 mV` vs `16.5 mV`; `MAIN`-only passes at `14.8 mV`), `pt_pll_vreg2` R+C drop/rejection/jitter (`TIM-38`), and ring-PLL reference spur coupling (`TIM-39`).

*Register-status note for v0:* `INT-32` (`c_*` macro control hookups), `INT-33` (provider host pad wiring), `INT-34` (`POR_BYPASS` pull-down), `PDN-12` (digital macro supply grid), and `pad_wirepad b8` (`CLAIM-B3`: MSLOT.1 slotting, `PL.10`, HBM 2 kV / CDM 2 A pass) are included in the v0 assembly, although `spec/risk-register.md` on `main` keeps assembly rows open until post-signoff merge.
