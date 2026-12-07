#!/usr/bin/env python3
"""Extracted R+C verification bench for pt_lo_mmd (LO-17 v5).
Measures N3 (3-period average), N1 (each single period in late window), max_n1_dev,
max_pair_dev, IDD, FB swing. Pass criterion: |N1 - N| < 0.5 and |N3 - N| < 0.5 (and >= 4 FB rises).
Strictly CPU-polite: nice -n 10, --cpus 1, max_workers <= 4.
Uses .save v(fb) i(VDD) so KLU uses minimal RAM and runs fast.
"""
import argparse, json, subprocess, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
MODELS = '/foss/pdks/gf180mcuD/libs.tech/ngspice'
CORNERS = {
    'tt': ('typical', 'res_typical', 'diode_typical', 'mimcap_typical', 'moscap_typical'),
    'ss': ('ss', 'res_ss', 'diode_ss', 'mimcap_ss', 'moscap_ss'),
    'ff': ('ff', 'res_ff', 'diode_ff', 'mimcap_ff', 'moscap_ff'),
}

def make_deck(inc_name, corner, temp, vdd, f_in, n_reg, amp, cm, ncyc=6, en=1, use_klu=True):
    mos, res, dio, mim, mcap = CORNERS[corner]
    n_tot = 2 * n_reg
    T = (ncyc + 1) * n_tot / f_in + 10e-9
    tstart = max(0.0, T - ncyc * n_tot / f_in - 2e-9)
    bits = ''.join(f'VN{k} n{k} 0 {vdd * ((n_reg >> k) & 1)}\n' for k in range(6))
    klu = 'klu ' if use_klu else ''
    return f"""* LO-17 pt_lo_mmd {corner} {temp}C {vdd}V f={f_in/1e9:.3f}G Nreg={n_reg} N={n_tot} en={en}
.include {MODELS}/design.ngspice
.lib {MODELS}/sm141064.ngspice {mos}
.lib {MODELS}/sm141064.ngspice {res}
.lib {MODELS}/sm141064.ngspice {dio}
.lib {MODELS}/sm141064.ngspice {mim}
.lib {MODELS}/sm141064.ngspice {mcap}
.temp {temp}
.option {klu}method=gear reltol=1e-3 abstol=1e-12 vntol=1e-6
.include {inc_name}
VDD vdd 0 {vdd}
VEN en 0 {vdd * en}
VLP lp 0 sin({cm} {amp} {f_in})
VLN ln 0 sin({cm} {-amp} {f_in})
{bits}X1 lp ln en n0 n1 n2 n3 n4 n5 fb vdd 0 pt_lo_mmd
CL fb 0 50f
.save v(fb) i(VDD)
.control
tran 5p {T:.12g} {tstart:.12g} 10p
wrdata fb.txt v(fb) i(VDD)
.endc
.end
"""

def run_one(args_tuple):
    default_net, out_dir, c = args_tuple
    net_path = Path(c.get('netlist', default_net)).resolve()
    tag = c.get('tag', 'nom')
    corner, temp, vdd = c['corner'], c['temp'], c['vdd']
    f_ghz, n_reg = c['f_ghz'], c['n_reg']
    amp, cm = c['amp'], c['cm']
    ncyc = c.get('ncyc', 6)
    en = c.get('en', 1)
    n_tot = 2 * n_reg
    f_in = f_ghz * 1e9
    name = f'{tag}__{corner}_{vdd:.2f}V_{f_ghz:.3f}G_Nr{n_reg}_N{n_tot}_en{en}'
    wd = out_dir / name
    wd.mkdir(parents=True, exist_ok=True)
    cached = wd / 'result.json'
    if cached.exists():
        res = json.loads(cached.read_text())
        if res.get('status') in ('PASS', 'SLIP', 'NO_DIV'):
            print(f'[{res["status"]:6s}] {name:58s} (CACHED) N3={res.get("n3")} N1_dev={res.get("max_n1_dev")} idd={res.get("idd_mA")}mA', flush=True)
            return res

    (wd / 'mmd.spice').write_text(net_path.read_text())
    (wd / '.spiceinit').write_text('set ngbehavior=hs\nset num_threads=1\n')
    solver = 'klu'
    t0 = time.time()
    deck = make_deck('mmd.spice', corner, temp, vdd, f_in, n_reg, amp, cm, ncyc=ncyc, en=en, use_klu=True)
    (wd / 'run.sp').write_text(deck)
    cmd = ['nice', '-n', '10', 'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '6g',
           '--entrypoint', '/bin/bash', '-e', 'OMP_NUM_THREADS=1', '-v', f'{wd}:/work', IMAGE, '-c',
           'cd /work && /foss/tools/bin/ngspice -b run.sp > run.log 2>&1']
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    log_txt = (wd / 'run.log').read_text(errors='replace') if (wd / 'run.log').exists() else ''
    if not (wd / 'fb.txt').exists() and any(k in log_txt for k in ('operating point could not be simulated', 'Transient op failed')):
        (wd / 'run.klu.log').write_text(log_txt)
        solver = 'default'
        deck = make_deck('mmd.spice', corner, temp, vdd, f_in, n_reg, amp, cm, ncyc=ncyc, en=en, use_klu=False)
        (wd / 'run.sp').write_text(deck)
        subprocess.run(cmd, capture_output=True, text=True, timeout=2400)
    elapsed = round(time.time() - t0, 1)

    res = dict(name=name, tag=tag, netlist=str(net_path.name), corner=corner, temp_C=temp, vdd_V=vdd,
               f_in_GHz=f_ghz, n_reg=n_reg, n_set=n_tot, amp_V=amp, cm_V=cm, en=en, solver=solver, wall_s=elapsed)
    f = wd / 'fb.txt'
    if not f.exists():
        res.update(status='SIM_FAIL', count_pass=False, rc=r.returncode, log_tail=log_txt[-400:])
        cached.write_text(json.dumps(res, indent=2) + '\n')
        print(f'[FAIL  ] {name:58s} SIM_FAIL rc={r.returncode} ({elapsed}s)', flush=True)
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
        res.update(status='NO_DIV', count_pass=False, periods_cyc=[], n3=None, n1_last=None, max_n1_dev=None)
    else:
        tail_r = rises[-6:]
        pers = [(tail_r[i + 1] - tail_r[i]) * f_in for i in range(len(tail_r) - 1)]
        eval_p = pers[-4:] if len(pers) >= 4 else pers
        n3 = float(np.mean(eval_p[-3:]))
        n_mean = float(np.mean(eval_p))
        n1_last = float(eval_p[-1])
        max_n1_dev = float(max(abs(p - n_tot) for p in eval_p))
        n3_dev = abs(n3 - n_tot)
        pair_devs = [abs((eval_p[i] + eval_p[i + 1]) - 2 * n_tot) for i in range(len(eval_p) - 1)]
        max_pair_dev = float(max(pair_devs)) if pair_devs else abs(n_mean - n_tot) * 2
        count_pass = (n3_dev < 0.5) and (max_n1_dev < 0.5)
        res.update(
            periods_cyc=[round(p, 4) for p in eval_p],
            n3=round(n3, 4),
            n_mean=round(n_mean, 4),
            n1_last=round(n1_last, 4),
            n3_dev=round(n3_dev, 4),
            max_n1_dev=round(max_n1_dev, 4),
            max_pair_dev=round(max_pair_dev, 4),
            count_pass=count_pass,
            status='PASS' if count_pass else 'SLIP',
        )
    cached.write_text(json.dumps(res, indent=2) + '\n')
    print(f'[{res["status"]:6s}] {name:58s} N3={res.get("n3")} N1_dev={res.get("max_n1_dev")} idd={idd_ma}mA ({elapsed}s)', flush=True)
    return res

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('netlist')
    ap.add_argument('outdir')
    ap.add_argument('cases_json')
    ap.add_argument('--jobs', type=int, default=4)
    args = ap.parse_args()
    out_dir = Path(args.outdir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = json.loads(Path(args.cases_json).read_text())
    with ThreadPoolExecutor(max_workers=min(args.jobs, 4)) as ex:
        results = list(ex.map(run_one, [(args.netlist, out_dir, c) for c in cases]))
    (out_dir / 'summary.json').write_text(json.dumps(results, indent=2) + '\n')

if __name__ == '__main__':
    main()
