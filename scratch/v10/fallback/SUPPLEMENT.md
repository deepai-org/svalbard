# v10 review of signed-off v9 fallback files

Use this supplement with the original ERRATA.md and LEDGER.md in each bundle.
The tables show the register changes. Use the linked updated bring-up notes alongside the original files.
The note hashes cover the full files, including changes outside the register. Performance gates require separate review.
No v10 geometry or promotion is implied.

## Open electrical gates

| Chip | Gate | Status | Evidence limit |
|---|---|---|---|
| Both | TIM-04 | Open | SPI request sequencing reproduced. Sustained regulated startup, correct division and restart remain unproven. |
| Wired | TIM-13 | Open | The v9 stage spread of 36.8 ps exceeds the 20 ps target. |
| Wired | WRX-01 | Open | No passing startup for a new recovery run. The v9 comparison had 304 PRBS7 mismatches in 2,092 bits. |
| RF | LO-05 and XT-08 | Open | All eight buffered mixer paths missed the sampled off limit with the upper tone. Leakage and board drive remain unqualified. |
| RF | R3 | Open | Direct ADC injection with an ideal clock cannot establish at least 4 ENOB through the DAC loopback. |
| RF | R5 | Open | Separate mixer, filter and converter traces cannot establish reception through the connected chain with its actual clock. |

For a standalone download, use the accompanying files by name. Relative links refer to the repository checkout.

[Risk register](../../../projects/programmable_transceiver_platform/spec/risk-register.md) with SHA-256 `5b1d2c503e9b35b35211f78a750d49184d36b3767cbce71ed118d826e93fc253`.

[Bring-up procedure](../../../projects/programmable_transceiver_platform/spec/bring-up.md)
with SHA-256 `a795143419f59e21b6882502cd6afce093497baa9690d7c51a987585ee9e688e`.

## pt_wired-v9

[Updated wired bring-up notes](../../../projects/programmable_transceiver_platform/integration/release/notes-wired.md)

All 14 mandatory sign-off checks passed with 27 recorded gate flags true. Unfilled density was informational. The recorded run GDS SHA-256 is `92484ead0d0b9482d30569ca6cf499c3ba622eb3498c76429800f39de63e6f9a`.
Precheck 1.8.3 (PDK 18519922) completed all 17 steps on the release GDS below.
Density, zero-area polygons, antenna and both DRC error counts were zero.
The original ledger lists all 123 requirements as errata and zero as passed. Layout smoke passed.

| File | SHA-256 |
|---|---|
| notes-wired.md (supplement) | `ea87a8caf71a9ed8ce28176e927f52f6f4fc30c6a46ecee27931267ca3e07e9b` |
| pt_chip_top.gds | `67dd90ed358ef922c1458919d703690c8a210e3614363bb5b87cb9808710c7a8` |
| ERRATA.md | `3e20bd66eb8fb2124fe5e4ad72e05a2a789ecfd36cbf0aaa5e28c004975e3a0b` |
| LEDGER.md | `7231f91fd6154267569ea298611b67240511078a177960eed3564d3cb2d6744d` |
| source.txt | `00672aac5e7f87596d854c9b578c5729d7825d626bd207cacc79540d849dc73d` |
| signoff.json | `ad04b427ee484e4e24cb98feb66ce2e70b7e602497e84669e4fe6332ef37187b` |
| summary.json | `5365417f126f59060229484f657c930a59cc564c9e6221eef8eb0d312cf97cf2` |
| precheck.log | `934f9442170d2dfe7e01c4e74e39c074fac846a1fccffd143b541c59a4f4ae3e` |
| precheck_out.oas | `d1ab0ab55f4aba8e301458ecbd5131b5de61fae9af2461a3087ac2cb91157cc4` |
| lvs.json | `47352f882bdae4c7506a3593cfe0c086f4a4ea42aa79a1b9ad072d92a93feca0` |
| route_regress.json | `39057c25278863519a9e7f91777fbd7d12b01a8f9ec9e5c71e6f8855c4c97d2d` |

134 released rows, 134 current rows, 2 new or amended, 0 absent from the current list.

| Score | Risk | Status | Description | Mitigation |
|---|---|---|---|---|
| 12 | WRX-23 (aka WRX-17) | open | CDR ring start: with a 1 µs enable ramp at the pessimistic ss corner the ring does not start; pessimistic tt with mismatch does not oscillate at the band bottom. Not diagnosed | v10 mitigation (firmware): toggle the CDR request 1→0→1 after `vreg_rx_ok` (bring-up §7, Wired CDR ring start). On the v9 R+C ring a plain enable gives no edge, while the 10 ns ideal toggle started the ring at TT/SS/FF and after a 1 µs low. With PFD mode high, TT kept running to 300 ns at ~680 MHz (target 600 MHz, not settled). Not yet shown: lock, data-mode tracking, SS/FF sustain, regulated rails, 100.5 µs SPI low. Verify on silicon via CLK_OBS; a layout start device is the v11 fix if the toggle fails. See `scratch/v10/wired-enable/`. — *wired_rx* |
| 9 | TIM-04 | open | Ring PLL HOLD fails extracted; host-follow clock runs on the TX ring as baseline and must not rely on HOLD | Keep initial host training on the TX ring. On v9 RF the TT C6 control gave no PH0 rise from 25 to 65 ns. A 10 ns ideal disable gave 14 PH0 rises but only one HF rise in that window. Its final PH0 period was 4.64 ns against 1.5625 ns required at 640 MHz. These fixed-rail tests do not qualify the regulated path. Enable the PLL bias trunk, keep REF running through regulation and check CLK_OBS 14 before using host_follow. The 1 MHz RTL sequence gives 100.5 µs low. Confirm frequency, division and sustained restart on the actual loop before relying on this procedure. See bring-up §7 and `scratch/v10/rf-startup/`. — *timing* |

## pt_rf-v9

[Updated rf bring-up notes](../../../projects/programmable_transceiver_platform/integration/release/notes-rf.md)

All 14 mandatory sign-off checks passed with 39 recorded gate flags true. Unfilled density was informational. The recorded run GDS SHA-256 is `32951a5cf832edfdd5948c1278b42666441bf89911effe515c1f82887b176e63`.
Precheck 1.8.3 (PDK 18519922) completed all 17 steps on the release GDS below.
Density, zero-area polygons, antenna and both DRC error counts were zero.
The original ledger lists all 100 requirements as errata and zero as passed. Layout smoke passed.

| File | SHA-256 |
|---|---|
| notes-rf.md (supplement) | `60306916ac9b64216d3fe5aeb55a594917a669fb075eba87ded62815c9cab5e9` |
| pt_chip_top.gds | `93f0647b83e34f9ae1780d938258c97acc54cbb17207694a9805a412ab5be673` |
| ERRATA.md | `7651549a85d2b3768655b0b3c610f83a9f4a946d10ce7215ff84667adc726289` |
| LEDGER.md | `f7fb462773aefc281fa0dfcb5e8cd22b78b231dbd3e071211606ceeb272a459d` |
| source.txt | `b95df9edf9038b0ec1477e01dc35e435ef8ed797b0bc8d15d2c63e1f5c3e24af` |
| signoff.json | `2c0a27385983991d1b595579acf0504cc8ed1667e7599b76186266a3f46ab5e6` |
| summary.json | `80d6d604aaecd592c3936fed69abc47fa56bd188b91b7f4ae2d45d9b68625d3e` |
| precheck.log | `edadf4952200ff84f48439a52faaff6de7d04a854dc28873c2e08f0ae27bd4b1` |
| precheck_out.oas | `43f691807ce9dd88efd324aace6721222344a225ab730be9a876e8651f6498f4` |
| lvs.json | `4468abd159e4bd703ef4e88950a9bce1e3dd01b5027945de539eb1f796a37b17` |
| route_regress.json | `39057c25278863519a9e7f91777fbd7d12b01a8f9ec9e5c71e6f8855c4c97d2d` |

165 released rows, 165 current rows, 2 new or amended, 0 absent from the current list.

| Score | Risk | Status | Description | Mitigation |
|---|---|---|---|---|
| 12 | LO-05 | demanded-mitigation | External LO drive against the pad clamp: the published `pt_lo_ext` a4 works from 0.4 Vpp at ss in the joint bench with the extracted mixers (48 rows), but that bench alone cannot qualify low drive on the board; high drive (about 4 Vpp open circuit) through the pad and package channel at ff is not co-simulated. REF_IN / BB_Q swap decision pending | Co-simulate `lo_ext` with the pads and the package channel at in-window corners; confirm I/Q error at low drive. The v9 nominal and distributed contact decks selected passive mode (EXT/INT/CMLSEL = 1/0/0) with clamped filter injection nodes. In the settled 2405 MHz mixer test with 1 pF per output, both ideal and buffered LO recovered 5 MHz. Q led I by 91.27° and 87.70° respectively. At the historical 4 Vpp open-circuit drive with width-aware routing, all eight buffered paths missed the 0.50 V off limit in 1,440/1,440 cycles each. The worst cycle minimum was 0.641 V. Ideal LO had zero misses. At 2395 MHz, Q reversed to −93.36° with ideal LO and −92.56° with buffered LO. Both offsets produced 5 MHz above mute on both channels. Every buffered path also missed turn-off in all 1,440 periods with the lower tone, mute and a separate −0.5 dB upper-tone trial. Attenuation raised the worst minimum to 0.644 V. Do not infer a safe drive setting. Repeat with the disabled tap and external CML (1/1/1) before judging the buffered path. See `scratch/v10/rf-signal/README.md`. In the v9 TT nominal package test at 4 Vpp per leg with 22 fF per LO wire, all eight RX paths missed the 0.50 V turn-off limit in 240/240 periods. Both distributed LO models also missed turn-off on all eight paths in 240/240 periods at 4 Vpp per leg. Q/I amplitude mismatch reached 2.24 dB and phase error reached 4.21° at different corners. Treat these as sensitivity results because default extraction overestimates wide-wire resistance. Matching each branch to its width-aware DC resistance reduced Q/I mismatch to 0.73–0.85 dB. All eight paths still missed turn-off in every measured cycle at both corners. Check switching and XT-08 leakage at the same drive and bias. See `scratch/v9/cross-verification/rf-spacing-adc/`. — *LO owner* |
| 9 | TIM-04 | open | Ring PLL HOLD fails extracted; host-follow clock runs on the TX ring as baseline and must not rely on HOLD | Keep initial host training on the TX ring. On v9 RF the TT C6 control gave no PH0 rise from 25 to 65 ns. A 10 ns ideal disable gave 14 PH0 rises but only one HF rise in that window. Its final PH0 period was 4.64 ns against 1.5625 ns required at 640 MHz. These fixed-rail tests do not qualify the regulated path. Enable the PLL bias trunk, keep REF running through regulation and check CLK_OBS 14 before using host_follow. The 1 MHz RTL sequence gives 100.5 µs low. Confirm frequency, division and sustained restart on the actual loop before relying on this procedure. See bring-up §7 and `scratch/v10/rf-startup/`. — *timing* |
