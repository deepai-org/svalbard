#!/usr/bin/env python3
"""Full 20-case extracted R+C verification matrix for v5 pt_lc_qvco5 (rf_v5s) + v4 r9 side-by-side + negative controls.
Strictly max 4 concurrent ngspice workers (nice -n 10, --cpus 1, OMP_NUM_THREADS=1)."""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, '/home/ubuntu/svalbard-v5b-qvco/scratch/v5/lo04')
import run_real_loads as rrl
import run_qvco_r5_ext as rx

RF_V5 = '/home/ubuntu/svalbard-v5b-qvco/scratch/v5/lo04/work_v5/rf_v5s'
RF_V4 = '/home/ubuntu/svalbard/scratch/lo/r4_qvco2/rft9f'
OUT = Path('/home/ubuntu/svalbard-v5b-qvco/scratch/v5/lo04/sim_v5_matrix')
OUT.mkdir(parents=True, exist_ok=True)

# Pre-process all needed (rfw, cw, rser) combinations sequentially to avoid any race
proc_dir = OUT / '_proc'
proc_dir.mkdir(exist_ok=True)
rx.SIM = proc_dir
for rfw in (RF_V5, RF_V4):
    for cw, rser in ((1.0, 0.0), (1.0, 5.0), (0.90, 5.0), (1.15, 5.0)):
        rx.processed(rfw, 'RC', cw, rser)

# Exact real-load cases
cases = [
    # Group 1: +/-15% L coverage at Q=3.5 (TT and SS 3.50V BYP=0)
    (RF_V5, dict(label='G1_TT_b0_L115_Q35',   corner='tt', temp=27, vdie=3.30, vq=2.765, band=0,  vt=2.32, qt=3.5, ls_scale=1.15, sub_mode='worst', cw=1.00, rser=0.0, route=40.0, T=40e-9)),
    (RF_V5, dict(label='G1_TT_b15_L085_Q35',  corner='tt', temp=27, vdie=3.30, vq=2.765, band=15, vt=0.30, qt=3.5, ls_scale=0.85, sub_mode='worst', cw=1.00, rser=0.0, route=0.0,  T=40e-9)),
    (RF_V5, dict(label='G1_SS_b0_L115_Q35',   corner='ss', temp=32, vdie=3.50, vq=2.756, band=0,  vt=2.31, qt=3.5, ls_scale=1.15, sub_mode='worst', cw=1.00, rser=5.0, route=40.0, T=40e-9)),
    (RF_V5, dict(label='G1_SS_b15_L085_Q35',  corner='ss', temp=32, vdie=3.50, vq=2.756, band=15, vt=0.30, qt=3.5, ls_scale=0.85, sub_mode='worst', cw=0.90, rser=5.0, route=0.0,  T=40e-9)),

    # Group 2: Nominal tuning range + Q=3.5..6.0 bracket + corners
    (RF_V5, dict(label='G2_TT_b0_L100_Q84',   corner='tt', temp=27, vdie=3.30, vq=2.765, band=0,  vt=2.32, qt=None, ls_scale=1.00, sub_mode='nominal', cw=1.00, rser=0.0, route=40.0, T=40e-9)),
    (RF_V5, dict(label='G2_TT_b15_L100_Q84',  corner='tt', temp=27, vdie=3.30, vq=2.765, band=15, vt=0.30, qt=None, ls_scale=1.00, sub_mode='nominal', cw=1.00, rser=0.0, route=0.0,  T=40e-9)),
    (RF_V5, dict(label='G2_TT_b4_L100_Q35',   corner='tt', temp=27, vdie=3.30, vq=2.765, band=4,  vt=1.40, qt=3.5, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=0.0, route=40.0, T=40e-9)),
    (RF_V5, dict(label='G2_SS_b4_L100_Q35',   corner='ss', temp=32, vdie=3.50, vq=2.756, band=4,  vt=1.40, qt=3.5, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=5.0, route=40.0, T=40e-9)),
    (RF_V5, dict(label='G2_SS_b4_L100_Q50',   corner='ss', temp=32, vdie=3.50, vq=2.756, band=4,  vt=1.40, qt=5.0, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=5.0, route=40.0, T=40e-9)),
    (RF_V5, dict(label='G2_SS_b4_L100_Q60',   corner='ss', temp=32, vdie=3.50, vq=2.756, band=4,  vt=1.40, qt=6.0, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=5.0, route=40.0, T=40e-9)),
    (RF_V5, dict(label='G2_SS315_b4_L100_Q35',corner='ss', temp=32, vdie=3.15, vq=2.530, band=4,  vt=1.30, qt=3.5, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=0.0, route=40.0, T=40e-9)),
    (RF_V5, dict(label='G2_FF_b4_L100_Q35',   corner='ff', temp=22, vdie=3.35, vq=2.772, band=4,  vt=1.40, qt=3.5, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=0.0, route=40.0, T=40e-9)),

    # Group 3: Q_min startup margin quantification
    (RF_V5, dict(label='G3_SS_b4_L100_Q25',   corner='ss', temp=32, vdie=3.50, vq=2.756, band=4,  vt=1.40, qt=2.5, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=5.0, route=40.0, T=40e-9)),
    (RF_V5, dict(label='G3_SS_b4_L100_Q20',   corner='ss', temp=32, vdie=3.50, vq=2.756, band=4,  vt=1.40, qt=2.0, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=5.0, route=40.0, T=40e-9)),
    (RF_V5, dict(label='G3_SS_b4_L100_Q15',   corner='ss', temp=32, vdie=3.50, vq=2.756, band=4,  vt=1.40, qt=1.5, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=5.0, route=40.0, T=40e-9)),
    (RF_V5, dict(label='G3_TT_b4_L100_Q15',   corner='tt', temp=27, vdie=3.30, vq=2.765, band=4,  vt=1.40, qt=1.5, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=0.0, route=40.0, T=40e-9)),

    # Group 4: Negative controls + direct v4 r9 side-by-side failure proof!
    (RF_V5, dict(label='G4_NEG_v5_EN0',       corner='tt', temp=27, vdie=3.30, vq=2.765, band=4,  vt=1.40, qt=None, ls_scale=1.00, sub_mode='nominal', cw=1.00, rser=0.0, route=40.0, en=0, T=40e-9)),
    (RF_V5, dict(label='G4_NEG_v5_Q10_SS',    corner='ss', temp=32, vdie=3.50, vq=2.756, band=4,  vt=1.40, qt=1.0, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=5.0, route=40.0, T=40e-9)),
    (RF_V4, dict(label='G4_V4r9_SS_PF85_Q35', corner='ss', temp=32, vdie=3.50, vq=2.759, band=15, vt=0.30, qt=3.5, ls_scale=0.85, sub_mode='worst', cw=0.90, rser=5.0, route=0.0,  T=40e-9)),
    (RF_V4, dict(label='G4_V4r9_SS_PF85_Q40', corner='ss', temp=32, vdie=3.50, vq=2.759, band=15, vt=0.30, qt=4.0, ls_scale=0.85, sub_mode='worst', cw=0.90, rser=5.0, route=0.0,  T=40e-9)),
]

t0 = time.time()
with ThreadPoolExecutor(max_workers=4) as ex:
    res = list(ex.map(lambda item: rrl.run_case(OUT, item[0], item[1]), cases))

(OUT / 'matrix_summary.json').write_text(json.dumps(res, indent=2, default=str) + '\n')
print(f"\n=== Completed {len(res)} cases in {time.time()-t0:.1f}s ===", flush=True)
