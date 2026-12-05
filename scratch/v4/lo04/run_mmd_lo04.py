#!/usr/bin/env python3
"""LO-04(a): Published pt_lo_mmd (r6b, origin/main GDS b3a45a26) frequency-ceiling audit.

Tests:
  - Full-coverage R+C + BIP/BIN gate R (rcx.py --recipe diag + gadd.py):
      * unmerged (8 already-cached ss 3.15 V runs 2.20-2.75 GHz)
      * rmerge 0.1 ohm (validated in LO-17 to <0.03 cyc and cross-checked at 2.75 GHz ss/3.15V)
  - Published C-only (analog/timing/generated/lo_mmd.ext.spice)
Strictly capped at --jobs <= 4 (--cpus 1, OMP_NUM_THREADS=1). Resumes cached result.json files.
"""
import argparse
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

V4B_TIMING = Path('/home/ubuntu/svalbard-v4b/projects/programmable_transceiver_platform/analog/timing')
RC_MMD = Path('/home/ubuntu/svalbard/scratch/v4b-sims/rc/lo_mmd/pt_lo_mmd.rc_gadd.spice')
RC_MMD_M01 = Path('/home/ubuntu/svalbard/scratch/v4b-sims/rc/lo_mmd/pt_lo_mmd.rc_gadd_m0p1.spice')
CONLY_MMD = V4B_TIMING / 'generated' / 'lo_mmd.ext.spice'
OUT_DIR = Path('/home/ubuntu/svalbard/scratch/v4b-sims/lo04/mmd')

ANALOG_IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
MODELS = '/foss/pdks/gf180mcuD/libs.tech/ngspice'
CORNER_LIBS = {
    'tt': ('typical', 'res_typical', 'diode_typical', 'mimcap_typical', 'moscap_typical'),
    'ss': ('ss', 'res_ss', 'diode_ss', 'mimcap_ss', 'moscap_ss'),
    'ff': ('ff', 'res_ff', 'diode_ff', 'mimcap_ff', 'moscap_ff'),
}


def nbits(n_tot: int):
    nreg = n_tot // 2
    assert 2 * nreg == n_tot and 16 <= nreg <= 63
    return [(nreg >> k) & 1 for k in range(6)]


def make_deck(inc_name: str, corner: str, temp: float, vdd: float, f_in: float, n_tot: int,
              amp: float, cm: float, ncyc: int = 7) -> tuple:
    mos, res, dio, mim, mcap = CORNER_LIBS[corner]
    T = (ncyc + 1) * n_tot / f_in + 10e-9
    tstart = max(0.0, T - ncyc * n_tot / f_in - 2e-9)
    bits = ''.join(f'VN{k} n{k} 0 {vdd * b}\n' for k, b in enumerate(nbits(n_tot)))
    deck = f"""* LO-04 pt_lo_mmd {corner} {temp}C {vdd}V f={f_in/1e9:.3f}G N={n_tot} amp={amp} cm={cm}
.include {MODELS}/design.ngspice
.lib {MODELS}/sm141064.ngspice {mos}
.lib {MODELS}/sm141064.ngspice {res}
.lib {MODELS}/sm141064.ngspice {dio}
.lib {MODELS}/sm141064.ngspice {mim}
.lib {MODELS}/sm141064.ngspice {mcap}
.temp {temp}
.option klu method=gear reltol=1e-3 abstol=1e-12 vntol=1e-6
.include {inc_name}
VDD vdd 0 {vdd}
VEN en 0 {vdd}
VLP lp 0 sin({cm} {amp} {f_in})
VLN ln 0 sin({cm} {-amp} {f_in})
{bits}X1 lp ln en n0 n1 n2 n3 n4 n5 fb vdd 0 pt_lo_mmd
CL fb 0 50f
.control
tran 5p {T:.12g} {tstart:.12g} 10p
wrdata fb.txt v(fb) i(VDD)
.endc
.end
"""
    return deck, T, tstart


def run_one(case: dict) -> dict:
    view = case['view']
    corner, temp, vdd = case['corner'], case['temp'], case['vdd']
    f_in, n_tot, amp, cm, tag = case['f_in'], case['n_tot'], case['amp'], case['cm'], case['tag']
    name = f'{view}__{tag}__{corner}_{vdd:.2f}V_{f_in/1e9:.3f}G_N{n_tot}_a{amp:.2f}'
    wd = OUT_DIR / name
    wd.mkdir(parents=True, exist_ok=True)
    cached = wd / 'result.json'
    if cached.exists():
        res = json.loads(cached.read_text())
        if res.get('status') in ('PASS', 'SLIP', 'NO_DIV'):
            print(f'[{res["status"]:6s}] {name:52s} (CACHED) N={res.get("n_mean")} idd={res.get("idd_mA")}mA', flush=True)
            return res

    net_src = {'rc': RC_MMD, 'rc_m01': RC_MMD_M01, 'conly': CONLY_MMD}[view]
    (wd / 'mmd.spice').write_text(net_src.read_text())
    deck, T, tstart = make_deck('mmd.spice', corner, temp, vdd, f_in, n_tot, amp, cm)
    (wd / 'run.sp').write_text(deck)
    (wd / '.spiceinit').write_text('set ngbehavior=hs\nset num_threads=1\n')

    t0 = time.time()
    cmd = [
        'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '4g',
        '--entrypoint', '/bin/bash', '-e', 'OMP_NUM_THREADS=1',
        '-v', f'{wd}:/work', ANALOG_IMAGE, '-c',
        'cd /work && /foss/tools/bin/ngspice -b run.sp > run.log 2>&1',
    ]
    subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    elapsed = round(time.time() - t0, 1)

    res = dict(
        name=name, view=view, tag=tag, corner=corner, temp_C=temp, vdd_V=vdd,
        f_in_GHz=round(f_in / 1e9, 4), n_set=n_tot, n_reg=n_tot // 2,
        amp_V_per_leg=amp, cm_V=cm, wall_s=elapsed,
    )
    f = wd / 'fb.txt'
    if not f.exists():
        res.update(status='SIM_FAIL', count_pass=False, note='no fb.txt')
        cached.write_text(json.dumps(res, indent=2) + '\n')
        return res

    d = np.loadtxt(f)
    t, vfb, ivdd = d[:, 0], d[:, 1], d[:, 3]
    mid = 0.5 * vdd
    rises = []
    for i in range(len(vfb) - 1):
        if vfb[i] <= mid < vfb[i + 1]:
            rises.append(t[i] + (mid - vfb[i]) / (vfb[i + 1] - vfb[i]) * (t[i + 1] - t[i]))

    idd_ma = round(-1e3 * float(np.mean(ivdd)), 2)
    res.update(idd_mA=idd_ma, fb_min_V=round(float(np.min(vfb)), 3),
               fb_max_V=round(float(np.max(vfb)), 3), n_rises=len(rises))

    if len(rises) < 4:
        res.update(status='NO_DIV', count_pass=False, periods_cyc=[], n_mean=None)
    else:
        tail_r = rises[-6:]
        pers = [(tail_r[i + 1] - tail_r[i]) * f_in for i in range(len(tail_r) - 1)]
        eval_p = pers[-4:] if len(pers) >= 4 else pers
        n_mean = float(np.mean(eval_p))
        max_dev = float(max(abs(p - n_tot) for p in eval_p))
        pair_devs = [abs((eval_p[i] + eval_p[i + 1]) - 2 * n_tot) for i in range(len(eval_p) - 1)]
        max_pair_dev = float(max(pair_devs)) if pair_devs else abs(n_mean - n_tot) * 2
        count_pass = (abs(n_mean - n_tot) < 0.05) and (max_dev < 0.5)
        res.update(
            periods_cyc=[round(p, 4) for p in eval_p],
            n_mean=round(n_mean, 4),
            max_single_dev_cyc=round(max_dev, 4),
            max_pair_dev_cyc=round(max_pair_dev, 4),
            count_pass=count_pass,
            status='PASS' if count_pass else 'SLIP',
        )

    cached.write_text(json.dumps(res, indent=2) + '\n')
    print(f'[{res["status"]:6s}] {name:52s} N={res.get("n_mean")} maxdev={res.get("max_single_dev_cyc")} idd={idd_ma}mA ({elapsed}s)', flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=4)
    args = ap.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    cases = []
    def add(view, tag, corner, temp, vdd, freqs_ghz, n_tot, amp, cm):
        for fg in freqs_ghz:
            cases.append(dict(view=view, tag=tag, corner=corner, temp=temp, vdd=vdd,
                              f_in=fg * 1e9, n_tot=n_tot, amp=amp, cm=cm))

    # Already cached unmerged R+C runs at ss 3.15 V (2.20-2.75 GHz)
    add('rc', 'die', 'ss', 32, 3.15, [2.20, 2.35, 2.40, 2.44, 2.48, 2.55, 2.65, 2.75], 40, 1.00, 1.38)
    # Lean 16-case ceiling & corner sweep using rmerge 0.1 ohm (plus 2.75 GHz cross-check vs unmerged!)
    add('rc_m01', 'die', 'ss', 32, 3.15, [2.75, 2.85, 2.95, 3.05], 40, 1.00, 1.38)
    add('rc_m01', 'vreg', 'ss', 32, 3.15, [2.48], 40, 0.65, 1.05)
    add('rc_m01', 'odd', 'ss', 32, 3.15, [2.48], 50, 1.00, 1.38)

    add('rc_m01', 'die', 'ss', 32, 3.50, [2.48, 2.96, 3.10, 3.25], 40, 1.10, 1.66)
    add('rc_m01', 'die', 'tt', 27, 3.30, [2.44, 3.03], 40, 1.10, 1.55)
    add('rc_m01', 'die', 'ff', 22, 3.35, [2.44, 3.04], 40, 1.10, 1.75)

    # C-only comparison at ss 3.15 V
    add('conly', 'die', 'ss', 32, 3.15, [2.85, 3.05], 40, 1.00, 1.38)

    with ThreadPoolExecutor(max_workers=min(args.jobs, 4)) as ex:
        results = list(ex.map(run_one, cases))

    out = OUT_DIR / 'mmd_lo04_summary.json'
    out.write_text(json.dumps(results, indent=2) + '\n')
    print(f'Wrote {out} ({len(results)} cases)', flush=True)


if __name__ == '__main__':
    main()
