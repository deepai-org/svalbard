"""pt_lo_mmd under the as-built RAIL_lod droop. Deck = lcvco/run_loop.py tb_mmd (published extracted generated/lo_mmd.ext.spice,
same sine input, same 50 fF FB load) with VDD replaced by DC offsets or the droop PWL, VSS (node 0 of the block) optionally shifted
against the input reference. Every FB period over the window is checked against N / f_in (miscount = any period off by > 0.05 input
cycles).  usage: mmd_droop.py <tag> <corner> <vnom> <f_in> <dv | wave:start_ns> [dvss] [ncnt]"""
import sys, json, shutil
from pathlib import Path
import numpy as np
L = '/home/ubuntu/svalbard/projects/programmable_transceiver_platform/analog/timing'
sys.path.insert(0, L + '/lcvco'); sys.path.insert(0, L)
import run_loop as rl
tf = rl.tf
H = Path(__file__).resolve().parent
NET = Path(sys.argv.pop(1)).resolve()
WAV = Path('/home/ubuntu/svalbard/.claude/worktrees/power-pincur/scratch/integration/m1-pdn/out/rf')
AMP = {'tt': (1.306, 1.46), 'ss': (1.085, 1.38)}   # per-leg amplitude / CM of the QVCO into the divider (rc_audit mmd cases)
N = int(__import__('os').environ.get('MMD_N', '50'))
tag, corner, vnom, f = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
src = sys.argv[5]; dvss = float(sys.argv[6]) if len(sys.argv) > 6 else 0.0
ncnt = int(sys.argv[7]) if len(sys.argv) > 7 else 6
temp = {'tt': 27, 'ss': 32, 'ff': 22}[corner]
amp, cm = AMP[corner]
wd = H / 'mmd_runs' / tag
wd.mkdir(parents=True, exist_ok=True)
(wd / 'lo_mmd.ext.spice').write_text(NET.read_text().replace('.subckt pt_lo_mmd_flat', '.subckt pt_lo_mmd').replace('.ends pt_lo_mmd_flat', '.ends'))
tset = 20e-9                                     # settle at nominal before the waveform starts
T = tset + (ncnt + 1) * N / f
if ':' in src:
    wave, st = src.split(':'); st = float(st) * 1e-9
    d = np.loadtxt(WAV / f'droop_asbuilt_lo_mmd_{wave}.txt'); Tp = 1.024e-6
    t = np.concatenate([d[:, 0], d[:, 0] + Tp]); v = np.tile(d[:, 1], 2)
    m = (t >= st) & (t <= st + T - tset)
    pts = [(0.0, vnom), (tset - 2e-9, vnom)] + [(tset + a - st, vnom + b) for a, b in zip(t[m], v[m])]
    pts[1] = (tset - 2e-9, vnom + 0.0)
    vsrc = 'VDD vdd vss PWL(' + ' '.join(f'{a:.6g} {b:.5g}' for a, b in [(0, vnom), (tset - 1e-9, vnom), (tset, pts[2][1])] + pts[3:]) + ')'
else:
    vsrc = f'VDD vdd vss {vnom + float(src)}'
body = rl.tb_mmd('lo_mmd.ext.spice', f, N, vnom, amp, cm, ncnt)
body = body.replace(f'VDD vdd 0 {vnom}\n', vsrc + f'\nVSSS vss 0 {dvss}\n').replace(' fb vdd 0 pt_lo_mmd', ' fb vdd vss pt_lo_mmd')
body = body.replace('CL fb 0 50f', 'CL fb vss 50f')
body = body.split('.tran')[0] + f'.save v(fb) v(vdd) v(vss)\n.tran 2p {T}\n.control\nrun\nwrdata fb.txt v(fb,vss) v(vdd,vss)\n.endc\n.end\n'
assert 'VSSS' in body and ' fb vdd vss pt_lo_mmd' in body
tf.ngspice(wd, 'mmd', rl.header(corner, temp).replace('.option method=gear', '.option klu method=gear') + body, timeout=20000)
x = np.loadtxt(wd / 'fb.txt'); tt, fb, vd = x[:, 0], x[:, 1], x[:, 3]
thr = np.interp(tt, tt, vd) / 2
up = np.where((fb[:-1] < thr[:-1]) & (fb[1:] >= thr[1:]))[0]
te = tt[up] + (thr[up] - fb[up]) / (fb[up + 1] - fb[up]) * (tt[up + 1] - tt[up])
te = te[te > tset - 5e-9]
per = np.diff(te) * f
r = dict(tag=tag, corner=corner, vnom=vnom, f_in=f, src=src, dvss=dvss, N=N, vdd_min=round(float(vd.min()), 4),
         periods_in_cycles=[round(float(p), 3) for p in per], miscount=bool(len(per) == 0 or np.any(np.abs(per - N) > 0.05)),
         n_edges=int(len(te)), t_edges_s=[float(x) for x in te], tset_s=tset)
(wd / 'fb.txt').unlink()
json.dump(r, open(wd / 'result.json', 'w'), indent=1)
print(json.dumps(r))
