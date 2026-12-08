# v6 Item 1-W: pt_wired first-light (2026-12-08)

**Verdict: no dead path.** The tt chain passes end to end; at ss 3.50 V the RX+CDR passes on the tt TX waveform.

Staged bench `fl6.py` (the full transistor chain in one deck would run ~6 h):
1. **TX (transistor):** v5 WTX run `A_tt25_c255_l2`: pt_wiredtx8 R+C (GDS d5005e37 = shipped), R+C pll_ring_core, R-aware pad_txpad a16_rtyp; MAIN 255, 2 nH bond, connector, 50 mm line, 50 Ω per leg. TERM_VCM is an ideal 1.65 V (pt_term_buffer is not in the deck; it is verified separately in Item 6). 2.364 Gb/s, far end 800 mVppd.
2. **Channel (python):** 10 cm FR4, 0.040 dB/cm/√GHz + 0.050 dB/cm/GHz per leg, minimum phase (1.04 dB at 1.2 GHz), TX edge jitter kept (29 ps rms), time-scaled to 2.4 Gb/s +300 ppm, fed as a 50 Ω Thevenin source.
3. **RX front end:** 100 nF → COB → pad_hspad R-aware → pt_ctle R+C (fresh extraction of the shipped 8bddf16d) → SL (+ pt_rxselect off, 80 fF). Then the SL waveform drives the cl6 CDR loop (see `../wrx01/REPORT.md`).

| Case | Result |
|---|---|
| FE tt | SL 1028 mVppd; ideal-clock eye 560 mV / 0.625 UI, 0 errors |
| FE ss 3.50 V | SL 1065 mVppd; eye 548 mV / 0.61 UI |
| **FL_tt** | **PASS** 0/2092, track −50 ppm, 0.24 UI pk-pk |
| **FL_tt_slrc** (R+C pt_slicer bank 75e4acfc) | **PASS** 0/2092, 0.32 UI pk-pk (close to the 0.35 limit) |
| **FL_ss350_txtt** (RX+CDR at ss 3.50 V, tt TX) | **PASS** 0/2092, residual +585, track −45 ppm |
| Negctl CTLE IBIAS open | fails: SL 3.5 mVpp, 414/2092 |
| Negctl P/N swap | fails: 2092/2092 (weak control: pure inversion) |

Caveats: the TX transistor run at ss 3.50 V was not done (it needs about 20 GB, over the 16 GB cap; in the docker image it dies at 0.2 ps, timestep too small). The pad R-aware model's record names GDS 074d5fb5 while the shipped pad_hspad is 5aeefe39 (not reconciled). Ring and ptrim are C-only; samplers behavioural except in the slrc run; PRBS is periodic (381-bit).

Files: `fl6.py`, `summfl.py`, `firstlight-wired-v6.json`, `tx/w6tx.py`, `rcx/ctle/`.
