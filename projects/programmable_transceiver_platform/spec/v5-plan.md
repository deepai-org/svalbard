# v5 Plan — Closing Spec-Compliance Errata for Both Chips (24 h Cycle, Pre-Silicon Only)

*Agreed 2026-12-06 by coordinators A & B from v4 signoff, extracted simulation, and measured build-time data.*

## 1. Goal & Boundary Conditions
- **Target ("Tier A"):** Maximize the number of stated interfaces in `projects/programmable_transceiver_platform/README.md` that meet spec on typical (`tt`) silicon across both chips:
  - `pt_wired`: PCIe Gen1 x1 (`2.5 Gb/s`), 1000BASE-X / SGMII, 2500BASE-X / XAUI (`3.125 GBd`), SATA Gen1/Gen2 (`1.5 / 3.0 Gb/s`), DisplayPort RBR / HBR (`1.62 / 2.7 Gb/s`), HDMI/DVI TMDS (`720p / 1080p`), HD-SDI, USB 2.0 HS / FS / LS.
  - `pt_rf`: 2.4–2.5 GHz Wi-Fi HE20 (20 MHz OFDM), BLE (1M, 2M, Coded, Channel Sounding), Bluetooth BR/EDR, IEEE 802.15.4, 2.4 GHz LoRa, custom I/Q—on the **on-chip LC QVCO** (preserving `lo_ext` and the board fallback LNA).
- **Standing slow-die derating rule:** Typical dies (`tt`) must meet full rate; slow dies (`ss`) may derate (e.g., `2.4 Gb/s` wired RX/TX, supply trim up to `3.50 V`). Slow-die derating items are NOT Tier-A blockers.
- **No characterization data before tapeout:** Characterization runs in parallel, so v5 cannot calibrate to measured silicon. Analog/RF margin must come from wide tunability and conservative R+C + lumped `±15% L / Q = 3.5..6` and `L_bond ∈ {1, 2, 3} nH` bracket verification.
- **Time budget (24 h total cycle, calibrated to v4's ~13 h post-freeze `rf` release):**
  - **`T+0h – T+10h`**: Parallel design & extracted verification (hard design freeze at `T+10h`; any item not clean reverts to its v4 GDS).
  - **`T+10h – T+11h`**: Rule-3 cross-review & merge to `main`.
  - **`T+11h – T+23h`**: Native assembly, `signoff.sh --all`, K1–K10, Precheck 1.8.2 (`0/0/0/0/0`), including **1 rebuild buffer per chip**.
  - **`T+23h – T+24h`**: Independent `verify_release --baseline v4`, docs/errata/notes, publish `pt_rf-v5` & `pt_wired-v5`.
  - *(Note: If the user instead allocates 24 h to design alone plus ~12–13 h post-freeze integration/release = ~36 h total, the stretch items in Section 4 promote into the main table.)*
- **Non-negotiable drop-in contract:** Strict **`0.000 µm` outline, pin, and OBS-clearance parity** on every changed macro so floorplans do not move and assembly passes on the first build.
- **Pre-freeze assembly trial (amend 2026-12-06, from v4):** outline/pin/OBS parity is necessary but not sufficient (v4 `LO-16` had exact parity and still needed 3 assembly fixes over 5 post-freeze `rf` builds). Every changed macro and every routing change must pass a place+route trial on the v4 chip (`place_lint`, `route_gate 0+0`, `MT.2a 0`, band, LVS by name) before the `T+10h` freeze, or revert to v4:
  - **Early trial by `T+7h`:** Item 4 (`lo_mmd`) and Item 6 routing sub-items, all in one combined build (Item 6 sub-items that miss it are dropped).
  - **Macro trial `T+8h..T+10h`:** Items 1 (`pt_core`), 3 (`WTX-08` driver/ring), 5 (`pt_lc_qvco5`) freeze their design at `T+8h`; one combined trial build runs `T+8..10h`; a failing macro reverts to its v4 GDS. To fit, the Item 2 `WRX-01` diagnosis cutoff moves to `T+1.5h` (both `pt_core` hardens run `T+1.5..7.5h`).
  - **Block signoff adds an M4/M5 OBS diff vs v4** (seconds): any OBS change within `5 µm` of a supply/strap pin is flagged at once.
- **Item 0 lands before `T0`** (script hardening on main and Rule-3 reviewed before v5 starts; `3d776924` is part 1), so the first v5 build uses the fixed scripts.
