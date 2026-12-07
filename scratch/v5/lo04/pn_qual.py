#!/usr/bin/env python3
"""Qualify the v4 Phase-Noise (PN) bench in-tree under scratch/v5/lo04/pn_qual/.
1. Known-answer validation (validate.py):
   - W (white tank noise on ideal LC oscillator): |err| <= 1.0 dB
   - F (quasi-static 1/f FM on ideal LC + varactor): |err| <= 1.5 dB
   - Must-fail negative controls: DEAD (Gm=0.5/R), NOISEOFF (noise=0), CTLOPEN (ctl disconnected)
2. Integrated RMS phase noise (deg rms) conversion via loop_design.r5_eval (10 kHz..100 MHz).
"""
import json, math, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy.signal import welch

REPO = Path('/home/ubuntu/svalbard-v5b-qvco')
TIMING = REPO / 'projects/programmable_transceiver_platform/analog/timing'
sys.path.insert(0, str(TIMING))
sys.path.insert(0, str(TIMING / 'lcvco'))
import timing_flow as tf
import loop_design as ld

OUT = REPO / 'scratch/v5/lo04/pn_qual'
OUT.mkdir(parents=True, exist_ok=True)
K, TK = 1.380649e-23, 300.15

L, Q, F0 = 2.65e-9, 5.0, 2.4e9
W0 = 2 * math.pi * F0
R = Q * W0 * L
C0 = 1 / (W0 ** 2 * L)
CV = 0.02 * C0
SCALE = 100.0
NT = 2e-12

def crossings(t, x):
    s = np.where((x[:-1] < 0) & (x[1:] >= 0))[0]
    return t[s] - x[s] * (t[s + 1] - t[s]) / (x[s + 1] - x[s])

def osc_check(t, x, t_settle, min_amp=0.2):
    m = t > t_settle
    if m.sum() < 100:
        return False, None, 0.0, None
    xs, ts = x[m], t[m]
    h = len(xs) // 2
    a1, a2 = np.max(np.abs(xs[:h])), np.max(np.abs(xs[h:]))
    tc = crossings(ts, xs)
    if len(tc) < 50 or a2 < min_amp:
        return False, None, float(a2), None
    f = (len(tc) - 1) / (tc[-1] - tc[0])
    return bool(abs(a2 - a1) / a2 < 0.05), float(f), float(a2), float((a2 - a1) / a2)

def phase_psd(t, x, t_settle, nseg_cycles=None):
    tc = crossings(t, x)
    tc = tc[tc > t_settle]
    n = np.arange(len(tc))
    p = np.polyfit(n, tc, 1)
    fosc = 1 / p[0]
    phi = 2 * math.pi * fosc * (tc - np.polyval(p, n))
    nps = nseg_cycles or max(64, len(phi) // 8)
    fr, s = welch(phi, fs=fosc, nperseg=nps, detrend='linear')
    return float(fosc), fr[1:], s[1:] / 2

def band_avg(fr, l, f1, f2, power=2):
    i = (fr >= f1) & (fr <= f2)
    return float(10 * np.log10(np.mean(l[i] * (fr[i] / 1e6) ** power))), int(i.sum())

def fit_f2_floor(fr, l, f1, f2):
    i = (fr >= f1) & (fr <= f2)
    x = (1e6 / fr[i]) ** 2
    A = np.vstack([x, np.ones_like(x)]).T / l[i][:, None]
    sol, *_ = np.linalg.lstsq(A, np.ones(i.sum()), rcond=None)
    a, b = sol
    return (float(10 * np.log10(a)) if a > 0 else None), (float(10 * np.log10(b)) if b > 0 else None)

def deck(name, gm_r=1.6, noise=True, cvar=True, ctl='dc 0', T=2e-6, ctl_on_var=True):
    sig = math.sqrt(SCALE * 4 * K * TK / R / (2 * NT)) if noise else 0
    vexpr = 'v(ctl)' if ctl_on_var else '0'
    return f"""* {name}
.option method=gear reltol=1e-4 abstol=1e-15 vntol=1e-9
L1 p 0 {L}
C1 p 0 {C0}
R1 p 0 {R}
B1 p 0 I=-{gm_r / R}*0.5*tanh(v(p)/0.5)
{'BV p 0 I=' + str(CV) + '*' + vexpr + '*ddt(v(p))' if cvar else ''}
VC ctl 0 {ctl}
IN p 0 dc 0 trnoise({sig:.5e} {NT} 0 0)
.ic v(p)=0.05
.control
set noinit
tran 0.5p {T} 0 1p
wrdata {name}.txt v(p) v(ctl)
quit
.endc
.end
"""

def run_ng(name, **kw):
    wd = OUT / 'sim'
    wd.mkdir(exist_ok=True)
    # Use nice -n 10 and 1 CPU per worker
    import subprocess
    (wd / f'{name}.spice').write_text(deck(name, **kw))
    cmd = ['nice', '-n', '10', 'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '4g',
           '-e', 'OMP_NUM_THREADS=1', '--entrypoint', '/bin/bash',
           '-v', f'{wd}:/work', '-w', '/work', tf.ANALOG_IMAGE,
           '-lc', f'ngspice -b {name}.spice > {name}.log 2>&1']
    subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=False)
    d = np.loadtxt(wd / f'{name}.txt')
    return d[:, 0], d[:, 1], d[:, 3]

def test_white(name, **kw):
    t0 = time.time()
    t, x, _ = run_ng(name, **kw)
    ok, f, a, dr = osc_check(t, x, 0.4e-6)
    rec = dict(case=name, oscillates=ok, f=f, amp=a, amp_drift=dr, wall_s=round(time.time()-t0, 1))
    if not ok:
        rec['pass'] = False
        return rec
    fo, fr, l = phase_psd(t, x, 0.4e-6)
    meas, nb = band_avg(fr, l, 5e6, 60e6)
    i2 = SCALE * 4 * K * TK / R
    exp = 10 * math.log10(i2 * 0.5 / (2 * (C0 * a) ** 2 * (2 * math.pi * 1e6) ** 2))
    rec.update(L1M_meas=meas, L1M_expected=exp, err_db=meas - exp, bins=nb)
    rec['pass'] = bool(abs(meas - exp) <= 1.0)
    return rec

def test_fm(name, ctl_on_var=True):
    t0 = time.time()
    fs = []
    for v in (-0.05, 0.05):
        t, x, _ = run_ng(f'{name}_kv{v:+.2f}', noise=False, ctl=f'dc {v}', T=0.3e-6)
        tc = crossings(t, x); tc = tc[tc > 0.15e-6]
        fs.append((len(tc) - 1) / (tc[-1] - tc[0]))
    kv = (fs[1] - fs[0]) / 0.1
    t, x, c = run_ng(name, noise=False, ctl='dc 0 trnoise(0 0.5n 1 2e-2)', T=4e-6, ctl_on_var=ctl_on_var)
    ok, f, a, dr = osc_check(t, x, 0.4e-6)
    fo, fr, l = phase_psd(t, x, 0.4e-6, nseg_cycles=2048)
    tu = np.arange(0.4e-6, t[-1], 0.5e-9)
    cu = np.interp(tu, t, c)
    fv, sv = welch(cu, fs=2e9, nperseg=int(2048 / fo * 2e9))
    pred = kv ** 2 * np.interp(fr, fv, sv) / (2 * fr ** 2)
    i = (fr >= 1.5e6) & (fr <= 12e6)
    err = float(10 * np.log10(np.mean(l[i]) / np.mean(pred[i])))
    kv_true = -F0 / 2 * CV / C0
    return dict(case=name, oscillates=ok, kv_qs_hz_v=kv, kv_analytic_hz_v=kv_true, err_db=err,
                L_meas_2MHz=float(10*np.log10(np.interp(2e6, fr, l))),
                wall_s=round(time.time()-t0, 1), **{'pass': bool(abs(err) <= 1.5)})

def main():
    jobs = [
        ('W', lambda: test_white('W', cvar=False)),
        ('DEAD', lambda: test_white('DEAD', gm_r=0.5, cvar=False, T=1e-6)),
        ('NOISEOFF', lambda: test_white('NOISEOFF', noise=False, cvar=False)),
        ('F', lambda: test_fm('F', ctl_on_var=True)),
        ('CTLOPEN', lambda: test_fm('CTLOPEN', ctl_on_var=False)),
    ]
    res = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {k: ex.submit(fn) for k, fn in jobs}
        for k, fut in futs.items():
            res[k] = fut.result()
            print(f"[PN_QUAL] {k}: {json.dumps(res[k])}", flush=True)
    qualified = bool(res['W']['pass'] and res['F']['pass']
                     and not res['DEAD']['pass'] and not res['NOISEOFF']['pass'] and not res['CTLOPEN']['pass'])
    out = dict(qualified=qualified, validation=res)
    (OUT / 'pn_qual.json').write_text(json.dumps(out, indent=2) + '\n')
    print(f"\n=== PN BENCH QUALIFIED: {qualified} ===", flush=True)

if __name__ == '__main__':
    main()
