# v5 WTX-08 swing: TERM_VCM raise (2/3 VDD divider in pt_txpad_bias): FALLBACK

Verdict (2026-12-07 ~00:50Z): not shipped. pt_txpad_bias keeps the v4 bias, and WTX-08 swing stays an erratum.
Gate 3 (pt_term_buffer headroom) fails by a wide margin, so the pad cannot get a raised TERM_VCM from the shipped buffer.

## Gate 3: pt_term_buffer (WTX-12), R+C 4eeffd1a: FAIL
- Bench: `tbuf/tbdc.py`.
  - Method: transmit_loaded_dc (sources held, MAIN/POST tail sense).
  - Fixture: `analog/pads/generated/wired-transmit-lifecycle.spice`, with the buffer replaced by a fresh `rc_audit/rcx.py` extraction.
  - Extraction: 37739 R, the same stats as the audit, recorded in `tbuf/rcx/rcx.json`.
  - REF: ideal divider set to the stated ratio.
- Known answer: tt 27 C, 3.3 V, REF 1.65 V gives MAIN 3.45 mV and MAIN+POST 13.4 mV. This is an exact reproduction of the published risk-register numbers.
- Limit 16.5 mV. Raw values are in `tbuf/summary.json`.

| case | REF | MAIN err | MAIN+POST err | TERM_VCM reached |
|---|---|---|---|---|
| tt 3.3 V (known answer) | 1.65 | 3.45 mV | 13.4 mV | 1.637-1.647 |
| tt 3.3 V | 2.20 | 444 mV | 559 mV | 1.64-1.76 |
| ss 32 C 3.15 V | 2.10 | 505 mV | 573 mV | 1.53-1.60 |
| ff 22 C 3.5 V | 2.33 | 395 mV | 576 mV | 1.76-1.94 |
| ss 3.15 V (ratio 0.55) | 1.73 | 137 mV | 205 mV | 1.53-1.56 |
| tt 3.3 V (ratio 0.55) | 1.82 | 60 mV | 175 mV | 1.64-1.70 |
| ss 3.15 V (ratio 0.6) | 1.89 | 295 mV | 363 mV | 1.53-1.56 |
| ss 3.15 V v4 (ratio 0.5) | 1.575 | 4.5 mV | **48.5 mV** | 1.53-1.56 |

- Cause: the output PMOS gate (xbuf.GAIN) sits at 0.56-0.8 V, so the device is fully on.
  - LOCAL_OUT tops out at about 2.75-2.8 V.
  - The LOCAL_OUT-to-OUT path then drops 0.6-1.1 V at the 20-35 mA load.
  - The buffer has no headroom for any REF increase.
- Phase margin was not measured: the loop is out of regulation at the new REF, so the REF-step runs were stopped.

**New finding (v4, WTX-12):** at ss 32 C, 3.15 V, REF 1.575 V, the shipped buffer gives a MAIN+POST error of 48.5 mV, against the 16.5 mV limit. The published WTX-12 pass is tt only. Bench: `tbuf/tbdc.py fx_rc.spice w_ss50 ss 32 3.15 0.5`.

## Gate 1: chain (ideal TERM_VCM source `VTV`, so the swing it shows cannot be reached on silicon)
- Bench: `w5.py` (s16 chain16; rate taken from the measured WORD_CLK40).
- Setup: R+C pt_wiredtx8 d5005e37, R+C v4 ring, a16 R-aware pad, MAIN 255.

| row | far swing | eye H / W | errors |
|---|---|---|---|
| v4, tt 3.24 target, 2 nH (A_tt324_c255_l2) | 0.794 Vppd | 0.371 V / 0.625 UI | 0/360 |
| VCM 2.2, tt 3.24 target (3.04 meas), 2 nH | 0.989 Vppd | 0.469 V / 0.625 UI | 0/360 |
| VCM 2.1, ss 3.15 V 2.5 target (2.37 meas), 2 nH | 0.891 Vppd | 0.573 V / 0.703 UI | 0/360 |

Not run: tt 1 nH and 3 nH, ff 3.24 Gb/s 1 nH, and the 3 pF negative control. The queue was stopped after gate 3 failed. Runs were one at a time under the post-reboot memory rule.

## Gate 2: pad_txpad DC stress: pass (DC only)
- Bench: `stress/*.sp` with `stress/parse.py`. Results are in `stress/summary.txt`.
- The pad netlist is `a16_rtyp.spice` (sha 6f3a0b7c), not committed.
- Worst |Vds|, |Vgd| and |Vgs| equal the supply in every case:
  - tt 3.30 V
  - ff 3.5 V: 3.46 V on 3.3 V devices, 3.50 V on 6 V devices
  - These match v4 and are within 3.63 / 6.6 V.
- TERM_ENABLE 0 (100BASE no-term mode): also within ratings.
- Transient overshoot was not checked.

## Gate 4: layout candidate (prepared, not committed)
- pt_txpad_bias with RR_T changed from 20 to 10 um. GDS 76b436f2 (v4 efe6e254).
- Checks:
  - Magic DRC 0
  - KLayout main 0 and antenna 0
  - Magic LVS unique match
  - KLayout read-back match, 39/39 devices
  - macro_parity ok (`txb/par/parity_nd.json`)
- Not committed, per the fallback. The circuits_ext.py edit was reverted.
