#!/usr/bin/env python3
"""LO-04(b): Lean 8-case QVCO r9 (origin/main pt_lc_qvco5.gds) oscillation & tuning verification
with REAL origin/main extracted tank loads (lo_ext a4 + lo_mmd r6b + lo_mmd_qdum + lo_obs)
at actual chip.conn lo_vreg TRIM=111/BYP=0 rails (including ss/3.15 V dropout = 2.564 V).
Strictly <= 4 concurrent ngspice workers (--cpus 1, OMP_NUM_THREADS=1).
"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ['QRFW'] = '/home/ubuntu/svalbard/scratch/lo/r4_qvco2/rft9f'
os.environ['QTOPC'] = 'topc9g.json'
os.environ['SPIRAL_SPICE'] = '/home/ubuntu/svalbard/scratch/lo-ap4/sp290/spiral.spice'

V4B_TIMING = Path('/home/ubuntu/svalbard-v4b/projects/programmable_transceiver_platform/analog/timing')
V4B_GEN = V4B_TIMING / 'generated'
OUT_DIR = Path('/home/ubuntu/svalbard/scratch/v4b-sims/lo04/qvco_v2')

sys.path.insert(0, '/home/ubuntu/svalbard/scratch/lo-ap4/q7')
import envq

OUT_DIR.mkdir(parents=True, exist_ok=True)
envq.HERE = OUT_DIR
envq.NETS['origin_main'] = dict(
    lo_ext=V4B_GEN / 'lo_ext.ext.spice',
    mmd=V4B_GEN / 'lo_mmd.ext.spice',
    qdum=V4B_GEN / 'lo_mmd_qdum.ext.spice',
    obs=V4B_GEN / 'lo_obs.ext.spice',
)

_orig_loads = envq.loads_text
def _patched_loads(wd, kind, v, n, obs_en=0, qdum_en=None, mmd_en=1, sel='emo'):
    s, h = _orig_loads(wd, kind, v, n, obs_en=obs_en, qdum_en=qdum_en, mmd_en=mmd_en, sel=sel)
    if (wd / 'mmd.spice').exists():
        txt = (wd / 'mmd.spice').read_text()
        (wd / 'mmd.spice').write_text(envq.tf.uniquify_subckts(txt, 'mmd', keep=('pt_lo_mmd',)))
    return s, h
envq.loads_text = _patched_loads


def run_qvco_case(item):
    label, case_str = item
    t0 = time.time()
    r = envq.one('runs', case_str)
    r['label'] = label
    r['wall_s'] = round(time.time() - t0, 1)
    summary = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()
               if k in ('label', 'case', 'f_hz', 'q_minus_i_deg', 'diff_peak_i_v', 'diff_peak_q_v',
                        'cm_v', 'i_qvco_ma', 'oscillates', 'wall_s')}
    print('[QVCO]', json.dumps(summary), flush=True)
    return r


def main():
    vreg_path = Path('/home/ubuntu/svalbard/scratch/v4b-sims/lo04/qvco/lo_vreg_trim7/vreg_trim7.json')
    vreg = json.loads(vreg_path.read_text()) if vreg_path.exists() else {}

    proc_dir = OUT_DIR / 'proc'
    proc_dir.mkdir(exist_ok=True)
    envq.rx.SIM = proc_dir
    for cw, rser in ((1.0, 0.0), (1.15, 5.0), (0.90, 5.0), (0.90, 0.0)):
        envq.rx.processed(os.environ['QRFW'], 'RC', cw, rser)

    vq_tt = 2.767      # 2.790 - 0.023 R+C derate
    vq_ss315 = 2.564   # 2.587 - 0.023 (lo_vreg dropout at VIN=3.15 V!)
    vq_ss350 = 2.759   # 2.782 - 0.023 (lo_vreg regulated at VIN=3.50 V)

    cases = [
        # Batch 1: TT & SS in-band + band edges on actual pt_rf lo_vreg rail
        ('TT_vreg_b0_top', f'TT:0:2.32:origin_main:route=40,vdie=3.30,vq={vq_tt},T=60e-9'),
        ('TT_vreg_b6_ism', f'TT:6:1.40:origin_main:route=40,vdie=3.30,vq={vq_tt},T=60e-9'),
        ('TT_vreg_b15_bot', f'TT:15:0.30:origin_main:route=0,vdie=3.30,vq={vq_tt},T=60e-9'),
        ('SS_3p15_vreg_b6_ism', f'SS:6:1.30:origin_main:route=40,vdie=3.15,vq={vq_ss315},T=60e-9'),
        # Batch 2: SS 3.50 V top/in-band + pessimistic PF85 Q=4 start + negative control
        ('SS_3p50_vreg_b0_top', f'SS:0:2.31:origin_main:route=40,vdie=3.50,vq={vq_ss350},T=60e-9'),
        ('SS_3p50_vreg_b6_ism', f'SS:6:1.40:origin_main:route=40,vdie=3.50,vq={vq_ss350},T=60e-9'),
        ('PF85_vreg3p50_b15_start', f'PF85:15:0.30:origin_main:route=0,vdie=3.50,vq={vq_ss350},T=60e-9'),
        ('NEG_IBIAS0', f'TT:6:1.40:origin_main:route=40,vdie=3.30,vq={vq_tt},ib=0,T=60e-9'),
    ]

    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(run_qvco_case, cases))

    out = dict(lo_vreg_trim7=vreg, vq_used=dict(tt=vq_tt, ss_3p15=vq_ss315, ss_3p50=vq_ss350), results=results)
    outpath = OUT_DIR / 'qvco_lo04_summary.json'
    outpath.write_text(json.dumps(out, indent=2, default=str) + '\n')
    print(f'Wrote {outpath}', flush=True)


if __name__ == '__main__':
    main()
