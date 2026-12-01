# BRD-02: Test-Board, Fixed 70-Pin COB Carrier & Companion FPGA Pinout / Obligation Audit

- **Author:** `coordinator-B (Antigravity)` — branch `review/vet2-f`, 2026-11-29
- **Status:** **Audit only** (every board change below is a **proposal** awaiting user/coordinator ruling; zero COB carrier parts or 70-pin connector pin assignments changed)
- **Sources audited:**
  - `spec/board-requirements.md` (`9581d856`, all 57 `B*` / `BP-*` / `HL-B*` rows)
  - `spec/fpga-connection-plan.md`, `spec/package-channel.md`, `spec/package-channel-{rf,wired}.json`, `spec/test-board-models.md`, `spec/risk-register.md` (`BRD-02`)
  - `integration/chips/{rf,wired}/bond_map.txt` (all 74 wire-bond sites per chip)

---

## 1. Executive Summary — Top Findings & Obligations That Cannot Be Built As Written

Auditing all 70 contacts of the fixed wafer.space mezzanine connector (`HC-PBB40C-70DP-0.4V-02`) and all 57 board obligations across both `pt_rf` and `pt_wired` exposed **six concrete buildability / safety / documentation blockers**:

1. **[CRITICAL — SILENT HARDWARE TRAP] Extra `VDD`/`VSS` bonds (`11` on `pt_rf`, `9` on `pt_wired`) exit on *signal* contacts and are UNDOCUMENTED in `board-requirements.md` and OMITTED from `package-channel-{rf,wired}.json`!**
   - On the unmodified wafer.space COB, only the 8 fixed supply fingers (`9,11,19,24,44,46,54,62`) and 6 ground contacts (`10,18,25,45,53,61`) connect to the COB supply/ground rails.
   - All extra `pad_xvdd_*` / `pad_xvss_*` bonds (`pad_xvdd_0/1` for `pt_rf` `RF_TX`/`LO`, `pad_xvdd_0/1/2` for `pt_wired` `WIRED_TX`/`PDS-9`, plus 9 `pt_rf` & 6 `pt_wired` ground return bonds) route out to **individual signal contacts on the 70-pin connector**!
   - **Consequence 1 (silent open bonds):** Because `BP-4` and `BP-5` list ONLY the 8 fixed supply & 6 fixed GND contacts, any test board built from `board-requirements.md` leaves **all 11 (`pt_rf`) / 9 (`pt_wired`) extra power/ground bonds floating open-circuit**, breaking `PDS-9`, `RF_TX`/`LO`/`WIRED_TX` IR drop, and RF/LO ground shielding!
   - **Consequence 2 (dead-short hazard across chips):** `pt_rf` and `pt_wired` have **opposite polarity (`VDD` vs `VSS` / signal)** on **six** shared contacts (`22, 26, 27, 47, 50, 55`): plugging a `pt_rf` COB into a `pt_wired` test board (or vice versa) **dead-shorts `VDD` to `GND` on contacts `47` and `50`** and drives `VDD` into `USB_DN` (`55`), `REF_IN` (`22`), and `RF_TX_N` (`27`)! **A single shared universal test board CANNOT hard-tie those pins — separate `pt_rf` and `pt_wired` test boards (or keyed 0 Ω jumpers / mechanical keying) are mandatory.**
2. **[HIGH — UNMET / CANNOT BE BUILT TODAY] `B18` & `B25` (`RF_RX` input match & trimmer tuning, `RFR-11..14`):** No matching network is qualified on the real COB channel (`≥ 6.5 nH` + `~0.9 pF/leg` ahead of the first test-board component); `S11` misses `−10 dB` (`−8.61` to `−9.84 dB` even with per-board tuning). Remains blocked on on-chip LNA input closure.
3. **[HIGH — PART CONFLICT] `B6` + `B6a` (`≤ 3 pF`, `≥ 1 GHz`, `≤ 0.3 ns`, `I_off` at `VCC=0`) vs `fpga-connection-plan.md` §2 (`5–7 pF`) & `HL-B3` (`≤ 10 pF`):**
   - Standard 10-bit 3.3 V powered-off-isolated FET bus switches (`SN74CB3Q3245`, `SN74CB3Q3861`, `PI3B3245`) have `C_io(on) = 5.5–7.5 pF` — violating `B6a` (`≤ 3 pF`) and pushing total line load (`FPGA pin 4–6 pF + trace 2–3 pF + switch 6 pF = 12–15 pF`) over `HL-B3` (`≤ 10 pF`)!
   - **Buildable resolution (proposed):** On the **22 high-speed host lines (`D2H[9:0], D2H_CLK, H2D[9:0], H2D_CLK`)**, either (a) **power the dedicated FPGA `VCCO = 3.3 V` host banks from a load-switched rail sequenced strictly after die power-good** (already permitted by `B6`, adds **0 pF**!), OR (b) use ultra-low-C high-speed analog/PCIe/USB switches (`≤ 2.5–3.0 pF` such as `PI3CH480` / `TS3A27518E` / `FSUSB42` arrays, checking `3.3 V` swing & `I_off`). Use standard powered-off-isolated switches (`SN74CB3Q3125` / `74LVC1G125` with `I_off`) on the 8 low-speed management/obs pins (`SPI_*`, `RESET_N`, `CLK_OBS`, `DBG_OBS0/1`).
4. **[HIGH — DOC CORRUPTION] `spec/package-channel.md` lines 59–61 have SWAPPED `pt_wired` East/West connector contacts!**
   - `package-channel.md:59–61` lists `AUX_CLK_P/N (22/23, 58/57)` on East and `POR_BYPASS (62, 20)` on West.
   - Authoritative `integration/chips/wired/bond_map.txt` and `spec/package-channel-wired.json` place **`AUX_CLK_P/N` on West `inputs[5:4]` (bond pads 62/61, contacts 20/21)** and **`POR_BYPASS` on East `bidir[16]` (bond pad 22, contact 58 — same contact on BOTH chips!)**.
   - Also `package-channel-{rf,wired}.json` name the SPI pins `HOST_CS_N/SCLK/MOSI/MISO` while `bond_map.txt` and `board-requirements.md` name them `SPI_CS_N/SCLK/MOSI/MISO` (cosmetic alias, worth aligning).
5. **[MED-HIGH — FPGA GPIO UNDERCOUNT] `fpga-connection-plan.md` budgets `30 chip + ~8 board = 38 IO`, whereas `board-requirements.md` actually demands `30 chip + 14–19 board = 44–49 IO`!**
   - Missing from the 8-GPIO count: `B17` `RF_TX` choke P-FET load-switch enable (1), `B39` 100BASE-TX TX CT supply enable (1), `B33` T/R switch (1), `B3` external LO enable/synth SPI (3–4), `B2` supply trimmer DAC/digipot + `B2a` thermal sensor + **BRD-02 board EEPROM** (shared I2C/SPI bus: 2–4 pins), plus `B6` switch enable/PG (2), `B41` antenna switch (3), PTA (3).
   - **Impact:** Still fits comfortably on Nexys Video FMC LPC (**68 SE**), ULX3S (**56 GPIO**), and DE10-Nano (**72 GPIO**), with ~7–23 pins spare — **provided** the board-control peripherals share one I2C/SPI bus!
6. **[MED — NO-NVM TRIM STORAGE ARCHITECTURE (`BRD-02`)]** Neither die has NVM. Every per-die calibration record (`supply_setpoint`, `VBG` 16-bit trim, `LNA` tank trim, `RXMIX` I/Q 6-bit offset, `BBF` 9-bit DCOC + `fc_fine`, `USB` HS bias code, `WIRE_TX` / `WIRE_RX` term trims, `die_class`) must live in an **on-test-board (or COB-serial-indexed) I2C EEPROM (`24LC02`/256 B per COB ID)** read by the FPGA soft-CPU / host bring-up script before running `tools/bringup/sequence.py`. Because the fixed COB has no EEPROM footprint, the test board must identify each COB manually (barcode / serial number entered to host) and store a JSON/EEPROM table keyed by COB serial number.

---

## 2. Complete 70-Pin Mezzanine Connector Audit (`pt_rf` vs `pt_wired`)

Fixed COB connector `HC-PBB40C-70DP-0.4V-02` (`0.3 A/contact`). Peak die current (`pt_wired` `TH-04`: `432 mA` total across 8 fixed supply contacts + 3 extra `VDD` contacts = `~39–54 mA/contact` average; `6` GND contacts + `4` shell tabs + `6–9` extra `VSS` contacts = `< 45 mA/contact`) is well within the `0.3 A/contact` rating **provided all supply & ground contacts are bonded to planes on the test board**.

### 2.1 Shared Fixed Contacts (Identical on Both Chips: 45 Contacts)
- **Fixed COB Supply Contacts (8, with COB 1 µF `C101–C108`):** `9, 11, 19, 24, 44, 46, 54, 62` → Test-board `VDD_DIE` (`B2`, `B2a`, `BP-4`).
- **Fixed COB Ground Contacts (6 + 4 shell tabs):** `10, 18, 25, 45, 53, 61` → Solid test-board `GND` plane (`BP-5`).
- **Common Signal / Management / Host Contacts (31):**
  - South `D2H[0..9]`, `D2H_CLK`: contacts `8, 6..1, 70..67` (11 lines)
  - South `RESET_N`: contact `7` (`B1`, `B49`)
  - South `SPI_CS_N, SPI_SCLK, SPI_MOSI, SPI_MISO`: contacts `66, 65, 64, 63` (`B50`, `B51`)
  - North `H2D[0..9]`, `H2D_CLK`: contacts `43..33` (11 lines)
  - North `CLK_OBS, DBG_OBS0, DBG_OBS1`: contacts `32, 31, 30` (`B10`, `HL-B8`)
  - North `ATB0, ATB1`: contacts `29, 28` (`B7`, `B10`)
  - East `POR_BYPASS`: contact `58` (`B51`, jumper to `VDD_DIE` on test board)
  - East `bidir[17]` (`pad_xvss_5`): contact `57` (**`VSS` on BOTH chips!**)

### 2.2 Chip-Specific Contacts (`24` Contacts — **6 Supply/Ground/Signal Conflicts Across Chips!**)

| Contact | Bond Pad | Side / Site | `pt_rf` Net (Instance) | `pt_wired` Net (Instance) | Cross-Chip Conflict? | Test-Board Obligation |
|---:|---:|---|---|---|---|---|
| 12 | 70 | W `inputs[11]` | `BB_I_P` (`pad_bb_i`) | **`VSS` (`pad_xvss_0`)** | Signal vs GND | `rf`: B20/B10; `wired`: **tie to GND** |
| 13 | 69 | W `inputs[10]` | `BB_I_N` (`pad_bb_i`) | **`VSS` (`pad_xvss_1`)** | Signal vs GND | `rf`: B20/B10; `wired`: **tie to GND** |
| 14 | 68 | W `inputs[9]` | `RF_RX_P` (`pad_rf_rx`) | `WMON` (`pad_wmon`) | Signal vs Signal | `rf`: B18/B5/B36; `wired`: B10 |
| 15 | 67 | W `inputs[8]` | `RF_RX_N` (`pad_rf_rx`) | **`VSS` (`pad_xvss_2`)** | Signal vs GND | `rf`: B18/B5; `wired`: **tie to GND** |
| 16 | 66 | W `inputs[7]` | `BB_Q_P` (`pad_bb_q`) | `TLP_TEST` (`pad_tlp`) | Signal vs Signal | `rf`: B20/B10; `wired`: B10 |
| 17 | 65 | W `inputs[6]` | `BB_Q_N` (`pad_bb_q`) | **`VSS` (`pad_xvss_3`)** | Signal vs GND | `rf`: B20/B10; `wired`: **tie to GND** |
| 20 | 62 | W `inputs[5]` | **`VSS` (`pad_xvss_0`)** | `AUX_CLK_P` (`pad_aux_clk`) | GND vs Signal | `rf`: **tie to GND**; `wired`: B16/B13 |
| 21 | 61 | W `inputs[4]` | **`VSS` (`pad_xvss_1`)** | `AUX_CLK_N` (`pad_aux_clk`) | GND vs Signal | `rf`: **tie to GND**; `wired`: B16/B13 |
| **22** | 60 | W `inputs[3]` | **`VDD` (`pad_xvdd_0`, RF_TX!)** | **`REF_IN` (`pad_ref`)** | **VDD vs SIGNAL!** | `rf`: **tie to `VDD_DIE` + 1 µF/100 nF**; `wired`: B23(3) |
| 23 | 59 | W `inputs[2]` | **`VSS` (`pad_xvss_2`)** | `REF_IN_N` (`pad_ref`) | GND vs Signal | `rf`: **tie to GND**; `wired`: B23(3) |
| **26** | 56 | W `inputs[1]` | **`RF_TX_P` (`pad_rf_tx`)** | **`VSS` (`pad_xvss_4`)** | Signal vs GND | `rf`: B4/B17 load-switched choke; `wired`: **tie to GND** |
| **27** | 55 | W `inputs[0]` | **`RF_TX_N` (`pad_rf_tx`)** | **`VDD` (`pad_xvdd_0`)** | **SIGNAL vs VDD!** | `rf`: B4/B17 load-switched choke; `wired`: **tie to `VDD_DIE` + decap** |
| **47** | 33 | E `bidir[25]` | **`VSS` (`pad_xvss_8`)** | **`VDD` (`pad_xvdd_1`, HS TX!)** | **DEAD SHORT VDD↔GND!** | `rf`: **tie to GND**; `wired`: **tie to `VDD_DIE` + decap** |
| 48 | 32 | E `bidir[24]` | `AUX_CLK_N` (`pad_aux_clk`) | `WTX_EXT_N` (`pad_wtx_ext`) | Signal vs Signal | `rf`: B3/B19 LO Q; `wired`: B12/B14 |
| 49 | 31 | E `bidir[23]` | `AUX_CLK_P` (`pad_aux_clk`) | `WTX_EXT_P` (`pad_wtx_ext`) | Signal vs Signal | `rf`: B3/B19 LO Q; `wired`: B12/B14 |
| **50** | 30 | E `bidir[22]` | **`VSS` (`pad_xvss_7`)** | **`VDD` (`pad_xvdd_2`, PDS-9!)** | **DEAD SHORT VDD↔GND!** | `rf`: **tie to GND**; `wired`: **tie to `VDD_DIE` + decap** |
| 51 | 29 | E `bidir[21]` | `REF_IN_N` (`pad_ref`) | `WIRE_TX_N` (`pad_wire_tx`) | Signal vs Signal | `rf`: B3/B19 LO I; `wired`: B22/B9/B39/B55 |
| 52 | 28 | E `bidir[20]` | `REF_IN` (`pad_ref`) | `WIRE_TX_P` (`pad_wire_tx`) | Signal vs Signal | `rf`: B3/B19 LO I; `wired`: B22/B9/B39/B55 |
| **55** | 25 | E `bidir[19]` | **`VDD` (`pad_xvdd_1`, LO!)** | **`USB_DN` (`pad_usb`)** | **VDD vs SIGNAL!** | `rf`: **tie to `VDD_DIE` + decap**; `wired`: B46/USB OVP |
| 56 | 24 | E `bidir[18]` | **`VSS` (`pad_xvss_6`)** | `USB_DP` (`pad_usb`) | GND vs Signal | `rf`: **tie to GND**; `wired`: B46/USB OVP |
| 59 | 21 | E `bidir[15]` | **`VSS` (`pad_xvss_4`)** | `WIRE_RX_N` (`pad_hs_rx`) | GND vs Signal | `rf`: **tie to GND**; `wired`: B23/B38/B40 |
| 60 | 20 | E `bidir[14]` | **`VSS` (`pad_xvss_3`)** | `WIRE_RX_P` (`pad_hs_rx`) | GND vs Signal | `rf`: **tie to GND**; `wired`: B23/B38/B40 |

---

## 3. Obligation-by-Obligation Buildability Matrix (`spec/board-requirements.md`)

| Status | Count | Rows & Summary |
|---|---:|---|
| **UNMET / CANNOT BE BUILT TODAY** | **2** | **`B18`, `B25`** (`RF_RX` input match & trimmer tuning: blocked on LNA input closure `RFR-11..14`). |
| **CONFLICT / MISSING SPEC (PROPOSED FIXES BELOW)** | **5** | **`BP-4`/`BP-5`** (omit the 11 `pt_rf` / 9 `pt_wired` extra `pad_xvdd_*`/`pad_xvss_*` connector contacts — mandatory tie-off + separate RF/wired test boards!); **`B6`/`B6a`/`HL-B3`** (standard 3.3 V bus switches are 5.5–7.5 pF > 3 pF `B6a`; recommend rail-sequenced FPGA `VCCO` bank for the 22 host lines + switches on the 8 mgmt/obs lines); **`B53(5)`/`B46`** (`PC-31` USB VBUS short: add test-board USB OVP switch); **`B9`/`B53(4)`** (TMDS sink back-feed: add test-board powered-off TMDS isolation switch); **`BRD-02` NVM** (no test-board EEPROM / COB-serial trim-reload spec yet). |
| **BUILDABLE WITH BENCH VERIFICATION REQUIRED** | **9** | **`B2a`/`BP-6`** (top-side cold finger `≤ 5.2 °C/W` over glob-top without pressing bonds — mechanical fixture must be built & thermally calibrated); **`B3`/`B19`/`B31`** (external LO drive window needs requalification on final bond map); **`B28`** (opaque cover — glob-top colour unconfirmed); **`B36`/`B46`/`B47`** (system ESD TVS + trace L simulation required before PCB release); **`B38`/`B39`** (100BASE-TX LC filter & 1500 Vrms isolation sim). |
| **BUILDABLE TODAY (NO BLOCKERS)** | **41** | `B1, B2, B52, B37, B49, B50, B51, B54, B26, B55, B7, B10, B48, B35, B4, B17, B5, B20, B33, B34, B41, B42, B43, B44, B45, B22, B23, B24, B40, B16, B12, B8, B11, B38a, B13, B14, B15, BP-1, BP-2, BP-3, BP-7, BP-8, BP-9, HL-B1, HL-B2, HL-B4, HL-B5, HL-B6, HL-B7, HL-B8` (including all `9581d856` test-board fixes!). |

---

## 4. Proposed Spec Updates (Proposals Only — Awaiting User / Coordinator Approval)

1. **Proposed `BP-4a` / `BP-5a` (Extra `VDD`/`VSS` COB contacts + separate RF/wired test boards):**
   - Explicitly mandate tying `pt_rf` contacts `22, 55` to `VDD_DIE` (with `1 µF + 100 nF` within 5 mm) and contacts `20, 21, 23, 47, 50, 56, 57, 59, 60` to `GND`; and `pt_wired` contacts `27, 47, 50` to `VDD_DIE` (with `1 µF + 100 nF`) and contacts `12, 13, 15, 17, 26, 57` to `GND`.
   - Mandate separate `pt_rf` and `pt_wired` test boards (never cross-mate without removing/re-populating 0 Ω straps on contacts `22, 26, 27, 47, 50, 55`).
2. **Proposed `package-channel.md` lines 59–61 fix:** Correct `pt_wired` East/West summary (`AUX_CLK_P/N` West `62/61, 20/21`; `POR_BYPASS` East `22, 58`) and align `HOST_*` → `SPI_*` naming.
3. **Proposed `B6a` / `fpga-connection-plan.md` alignment:** Recommend powering the FPGA's two 3.3 V host-link banks from a load-switched `VCCO_HOST` rail sequenced strictly after die power-good (0 pF load penalty on `HL-B3`), using powered-off-isolated switches only on the 8 low-speed management/obs pins; update `fpga-connection-plan.md` GPIO budget from `~38` to `44–49` IO (still fits Nexys Video FMC 68 / ULX3S 56 / DE10-Nano 72).
4. **Proposed `B56` (Test-board trim storage, `BRD-02`):** Specify a test-board I2C EEPROM (or host-side JSON database keyed by COB serial number) storing per-die `supply_setpoint`, `die_class`, `VBG`, `LNA`, `RXMIX`, `BBF`, `USB HS`, and `WIRE` trims, loaded automatically by `tools/bringup/sequence.py` on every boot/brownout recovery.
5. **Proposed `B46`/`B9` additions (from `PP-03`):** Test-board USB 2.0 HS OVP/isolation switch on contacts `56/55` (`PC-31`) and powered-off-isolated TMDS switch on contacts `52/51` (TMDS carriers).
