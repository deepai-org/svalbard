# v10 backlog (carried from v9)

v9 shipped with errata under the v9-plan fallbacks (user ruling 2026-12-12: submit with errata, push open work to v10). Tags `pt_wired-v9` (GDS `67dd90ed`) and `pt_rf-v9` (GDS `93f0647b`).

- **TIM-13 (wired):** ring phase spread 36.8 ps tt (ff 15.1, ss 91.5) vs ±20 ps; v9-plan Item 3 gate missed.
- **CDR startup (both):** extracted R+C `pt_pll_ring` does not start from the C6 clamp-precharge state; signed v8 ring fails the same test. A VENR low/high re-enable starts it; no firmware path yet.
- **RFT-03 (rf):** 0/330 cases meet EVM and power; v9-plan Item 3 gate missed.
- **WRX-01 (wired):** n5 closed loop misses 304/2092 at +1320 ppm.
- **rf LO mixer turn-off, RFR-01 RX noise:** open.
- **Raw by-name LVS:** 8 wired / 11 rf findings (release LVS gate passes).
- **Ledger (Item 4):** rows without shipped-geometry evidence remain errata.
- **Signoff self-test:** add a hand-ECO route.log fixture and negative control; drt baseline is provisional (`ad4d3ed1`).
