#!/usr/bin/env python3
"""Exact small-signal RC-extracted -Gm * Rp_loaded startup margin table: v5 (rf_v5s) vs v4 r9 (rft9f)."""
import json, re, subprocess, sys
from pathlib import Path

REPO = Path('/home/ubuntu/svalbard-v5b-qvco')
TIMING = REPO / 'projects/programmable_transceiver_platform/analog/timing'
sys.path.insert(0, str(TIMING))
sys.path.insert(0, str(TIMING / 'lcvco'))
import timing_flow as tf
import run_lcvco as rl
import run_qvco_r5_ext as rx

OUT = REPO / 'scratch/v5/lo04/ac_margin'
OUT.mkdir(parents=True, exist_ok=True)
rx.SIM = OUT / 'proc'
rx.SIM.mkdir(exist_ok=True)

# Loaded tank conductance measured with exact extracted lo_ext + lo_mmd + lo_mmd_qdum + lo_obs + acinv + 0.5 ohm feed at 2.45 GHz
GTANK = {
    'Q35_L100': 7.52,   # Rp_loaded = 133.0 ohm (G_spiral = 6.63 mS)
    'Q35_L085': 8.94,   # Rp_loaded = 111.8 ohm (G_spiral = 7.85 mS)
    'Q35_L115': 6.49,   # Rp_loaded = 154.0 ohm (G_spiral = 5.72 mS)
    'Q40_L085': 8.10,   # Rp_loaded = 123.5 ohm (G_spiral = 6.97 mS)
}

RF_V5 = str(REPO / 'scratch/v5/lo04/work_v5/rf_v5s')
RF_V4 = '/home/ubuntu/svalbard/scratch/lo/r4_qvco2/rft9f'

def eval_one(tag, rfw, corner, temp, vdd_lo, vdie, cw, rser, band, vt, gt_key):
    fn = rx.processed(rfw, 'RC', cw, rser)
    txt = (rx.SIM / fn).read_text()
    cvar = 10.5 if vt > 2.0 else (44.0 if vt < 0.5 else 25.0)
    def rep_var(m):
        am = re.search(r'AREA=(\S+)', m.group(0))
        area_um2 = float(am.group(1)) * 1e12 if am else 10.0
        return f"C{m.group(1)} {m.group(2)} {m.group(3)} {cvar * area_um2 / 10.0:.2f}f"
    txt2 = re.sub(r'^(X\S+)\s+(\S+)\s+(\S+)\s+pt_var_nwell\s+.*$', rep_var, txt, flags=re.M)
    ac_fn = f'ac_{tag}.spice'
    (OUT / ac_fn).write_text(txt2)
    pn = rx.ports(rfw, 'RC')
    conn = {'VSS': '0', 'IP': 'ip', 'IN': 'in', 'QP': 'qp', 'QN': 'qn',
            'TSI': 'tsi', 'TSQ': 'tsq', 'VDDCI': 'vddci', 'VDDCQ': 'vddcq'}
    for p in pn:
        b = re.match(r'(B\d)_[IQ]', p)
        if b: conn[p] = b.group(1).lower()
        elif p.startswith('VDD_'): conn[p] = 'vdd'
        elif p.startswith('VTUNE'): conn[p] = 'vt'
        elif p.startswith('IBIAS'): conn[p] = 'ibias'
        elif p.startswith('CMLSEL'): conn[p] = 'cmlsel'
    xline = 'XRF ' + ' '.join(conn[p] for p in pn) + ' pt_lc_qvco_rf'
    bits = ''.join(f'VB{k} b{k} 0 {vdie if (band >> k) & 1 else 0}\n' for k in range(4))
    deck = rl.hdr(corner, temp) + f""".include {ac_fn}
VDD vdd 0 {vdd_lo}
VCS cmlsel 0 0
VT vt 0 {vt}
IB vdd ibias 10u
XNB ibias ibias 0 0 nfet_03v3 w=1.44u l=1.0u
{bits}{xline}
VACI ip in dc 0 ac 1
VACQ qp qn dc 0 ac 0
.control
op
print v(ip) v(vddci) v(tsi) v(ibias) i(VDD)
ac lin 3 2.40g 2.50g
let ydiff = -i(VACI)
let gdiff = real(ydiff)
let cdiff = imag(ydiff)/(2*pi*frequency)
let yq = -i(VACQ)
let gcp = real(yq)
print frequency gdiff gcp cdiff
quit
.endc
.end
"""
    (OUT / f'{tag}.spice').write_text(deck)
    cmd = ['nice', '-n', '10', 'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '2g',
           '-e', 'OMP_NUM_THREADS=1', '--entrypoint', '/bin/bash',
           '-v', f'{OUT}:/work', '-w', '/work', tf.ANALOG_IMAGE,
           '-lc', f'ngspice -b {tag}.spice > {tag}.log 2>&1']
    subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    log = (OUT / f'{tag}.log').read_text(errors='replace')
    d = dict(tag=tag, gt_key=gt_key, g_tank_loaded_ms=GTANK[gt_key])
    for k, pat in [('vip_v', r'v\(ip\)\s*=\s*([-+0-9.eE]+)'),
                   ('vddci_v', r'v\(vddci\)\s*=\s*([-+0-9.eE]+)'),
                   ('vtsi_v', r'v\(tsi\)\s*=\s*([-+0-9.eE]+)'),
                   ('ivdd', r'i\(vdd\)\s*=\s*([-+0-9.eE]+)')]:
        m = re.search(pat, log)
        d[k] = round(float(m.group(1)), 4) if m else None
    m = re.search(r'1\s+2\.450000e\+09\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)', log)
    d['neg_gm_ms'] = round(-float(m.group(1)) * 1e3, 3) if m else None
    d['gcp_ms'] = round(float(m.group(2)) * 1e3, 3) if m else None
    d['i_tot_ma'] = round((-d['ivdd'] - 10e-6) * 1e3, 2) if d['ivdd'] is not None else None
    d['margin_loaded'] = round(d['neg_gm_ms'] / GTANK[gt_key], 2) if d['neg_gm_ms'] else None
    g_sp = {'Q35_L100': 6.63, 'Q35_L085': 7.85, 'Q35_L115': 5.72, 'Q40_L085': 6.97}[gt_key]
    d['margin_spiral_only'] = round(d['neg_gm_ms'] / g_sp, 2) if d['neg_gm_ms'] else None
    return d

cases = [
    ('v5_TT_b4_Q35_L100',       RF_V5, 'tt', 27, 2.765, 3.30, 1.00, 0.0,  4, 1.40, 'Q35_L100'),
    ('v5_SS_b4_Q35_L100',       RF_V5, 'ss', 32, 2.756, 3.50, 1.00, 5.0,  4, 1.40, 'Q35_L100'),
    ('v5_SS_b15_Q35_L085_PF85', RF_V5, 'ss', 32, 2.756, 3.50, 0.90, 5.0, 15, 0.30, 'Q35_L085'),
    ('v5_SS_b0_Q35_L115',       RF_V5, 'ss', 32, 2.756, 3.50, 1.00, 5.0,  0, 2.31, 'Q35_L115'),
    ('v5_SS315_b4_Q35_L100',    RF_V5, 'ss', 32, 2.530, 3.15, 1.00, 0.0,  4, 1.30, 'Q35_L100'),
    ('v5_FF_b4_Q35_L100',       RF_V5, 'ff', 22, 2.772, 3.35, 1.00, 0.0,  4, 1.40, 'Q35_L100'),
    ('v4_TT_b6_Q35_L100',       RF_V4, 'tt', 27, 2.765, 3.30, 1.00, 0.0,  6, 1.40, 'Q35_L100'),
    ('v4_SS_b6_Q35_L100',       RF_V4, 'ss', 32, 2.759, 3.50, 1.00, 5.0,  6, 1.40, 'Q35_L100'),
    ('v4_SS_b15_Q35_L085_PF85', RF_V4, 'ss', 32, 2.759, 3.50, 0.90, 5.0, 15, 0.30, 'Q35_L085'),
    ('v4_SS_b15_Q40_L085_PF85', RF_V4, 'ss', 32, 2.759, 3.50, 0.90, 5.0, 15, 0.30, 'Q40_L085'),
]
res = []
print(f"{'Case':26s} | {'-Gm(mS)':7s} | {'G_load':6s} | {'M_load':6s} | {'M_spir':6s} | {'Vddci':6s} | {'Vtsi':6s} | {'I(mA)':6s}")
print('-'*88)
for args in cases:
    d = eval_one(*args)
    res.append(d)
    print(f"{d['tag']:26s} | {d['neg_gm_ms']:7.2f} | {d['g_tank_loaded_ms']:6.2f} | {d['margin_loaded']:5.2f}x | {d['margin_spiral_only']:5.2f}x | {d['vddci_v']:6.3f} | {d['vtsi_v']:6.3f} | {d['i_tot_ma']:6.2f}", flush=True)
(OUT / 'ac_margin_summary.json').write_text(json.dumps(res, indent=2) + '\n')
