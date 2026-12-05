# RFT-06: Extracted RF TX Chain Bench with Real `pt_lo_txbuf` LO

Parameterized end-to-end TX chain bench (`pt_txmix_i` + `pt_txmix_q` + `pt_txsum` + `pt_rfdriver` `i13`) driven by real extracted `pt_lo_txbuf` LO waveforms (or ideal rail-to-rail square LO baseline).

## Architecture & Methodology
- **RF TX netlists (`--rf-view rc`, default):** Full-coverage Magic `extresist` (`rcx.py --recipe diag`, supplies resisted, `fixcap16` 0.0% ground-C match) extracted from `origin/main` (`74ff40ba`) GDS files in `/home/ubuntu/svalbard/scratch/v4b-sims/rc/`, with `gatefix.py` hand gate-poly resistance applied to `pt_rfdriver` (`i13`) per `RFT-07`.
- **Board match:** Computed automatically per `rfdriver` view from its `zout` AC admittance at `2.44 GHz` (`tt / 27 °C / 3.30 V`, 2 Ω + 1 pF pad model, `Q=30` tuning chokes, 200:50 Ω ideal balun + 1.0 dB insertion loss -> 50 Ω load), matching `analog/rf_tx/chain_check.py`.
- **Two-stage exact real-LO handoff (`--sim-mode twostage`, default on R+C):**
  1. **Stage 1:** Real extracted `pt_lo_txbuf` driving real extracted `pt_txmix_i` + `pt_txmix_q` + `pt_txsum` for `60 ns + window` (`2.44 GHz` differential sine input at realistic `lo_ext + 2.1 mm M4` amplitude: `0.25 V/leg` at `tt/ff`, `0.17 V/leg` at `ss`, `CM = 2.5 V`, `22 fF` local wire cap). Captures exact dynamically-loaded settled `loip/loin/loqp/loqn` waveforms and steady-state `lo_txbuf` current.
  2. **Stage 2:** Full `pt_txmix_i` + `pt_txmix_q` + `pt_txsum` + `pt_rfdriver` (`i13`) + matched board load driven by the exact Stage-1 settled LO waveforms (phase-aligned baseband at `61 MHz = F_LO / 40`), using sparse solver (KLU fails DC OP on the 18,473-R `rfdriver` netlist per `rcx.py` fallback rule).
- **Direct co-sim (`--sim-mode cosim`):** Single-netlist 5-block co-simulation (validated against `twostage` on C-only `rf_tx`).

## How to Re-Run Once the `LO-16` R+C-Fixed `pt_lo_txbuf` Lands

```bash
# 1. Extract the new LO-16-fixed lo_txbuf GDS with qualified rcx.py:
python3 /home/ubuntu/svalbard-v4b/scratch/reviews/rc_audit/rcx.py \
  /path/to/new_lo_txbuf.gds pt_lo_txbuf \
  /home/ubuntu/svalbard/scratch/v4b-sims/rc/lo_txbuf_lo16fix \
  --ref /home/ubuntu/svalbard-v4b/projects/programmable_transceiver_platform/analog/timing/generated/lo_txbuf.ext.spice

# 2. Run RFT-06 on the full R+C TX chain (closes BOTH LO-16 and RFT-06):
python3 /home/ubuntu/svalbard/scratch/v4b-sims/rft06/run_rft06.py \
  --rf-view rc \
  --txbuf /home/ubuntu/svalbard/scratch/v4b-sims/rc/lo_txbuf_lo16fix/pt_lo_txbuf.rc.spice \
  --txbuf-label lo16_fixed_rc \
  --corners tt_3p30,ss_3p50,ss_3p15 \
  --modes cw_sat,ssb_lin,ssb_sat \
  --jobs 4
```

Outputs are written to `/home/ubuntu/svalbard/scratch/v4b-sims/rft06/rc__lo16_fixed_rc.json` and per-case subdirectories.
