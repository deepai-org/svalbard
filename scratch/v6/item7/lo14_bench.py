#!/usr/bin/env python3
"""LO-14 pt_lo_obs extracted R+C & C-only corner bench (strictly sequential, <=4g RAM, no .raw saved)."""
import argparse, json, math, os, re, subprocess, time
from pathlib import Path

ANALOG_IMAGE = 'docker.io/hpretl/iic-osic-tools@sha256:89641950bbf247c522188629992b6271e391e38372ca0f8e3c850480874948a3'
MODELS = '/foss/pdks/gf180mcuD/libs.tech/ngspice'
UIDGID = f'{os.getuid()}:{os.getgid()}'

MEAS_RE = re.compile(r'^\s*([a-z0-9_]+)\s*=\s*([-+0-9.eE]+)', re.M)

def header(corner, temp, klu=True):
    res = {'typical': 'res_typical', 'tt': 'res_typical', 'ss': 'res_ss', 'ff': 'res_ff'}[corner]
    c = 'typical' if corner == 'tt' else corner
    diode = f'diode_{c}' if c in ('ss', 'ff') else 'diode_typical'
    return (
        f'.lib {MODELS}/sm141064.ngspice {c}\n'
        f'.lib {MODELS}/sm141064.ngspice {res}\n'
        f'.lib {MODELS}/sm141064.ngspice {diode}\n'
        f'.include {MODELS}/design.ngspice\n'
        f'.temp {temp}\n'
        '.option method=gear reltol=1e-3\n'
        + ('.options klu\n' if klu else '')
    )

def make_deck(inc_name, corner, temp, v, f, amp, cm=1.7, en_mode='on', cl='2p', T=40e-9, klu=True, probe_nodes=None):
    if en_mode == 'on':
        ven = f'VEN en 0 pwl(0 0 2n 0 2.1n {v})\n'
    elif en_mode == 'off':
        ven = 'VEN en 0 0\n'
    else:
        raise ValueError(en_mode)

    if amp > 0:
        vsrc = f'VP lp 0 sin({cm} {amp} {f})\nVN ln 0 sin({cm} {-amp} {f})\n'
    else:
        vsrc = f'VP lp 0 {cm}\nVN ln 0 {cm}\n'

    extra = ''
    if probe_nodes:
        for pn in probe_nodes:
            sname = re.sub(r'[^a-zA-Z0-9_]', '_', pn)
            extra += (
                f'.measure tran vmax_{sname} max v({pn}) from=20n to={T}\n'
                f'.measure tran vmin_{sname} min v({pn}) from=20n to={T}\n'
                f'.measure tran vavg_{sname} avg v({pn}) from=20n to={T}\n'
            )

    deck = (
        header(corner, temp, klu=klu)
        + f'.param vth={v / 2}\n'
        + f'.include {inc_name}\n'
        + f'VDD vdd 0 {v}\n'
        + ven
        + vsrc
        + 'X1 lp ln en obs vdd 0 pt_lo_obs\n'
        + f'CL obs 0 {cl}\n'
        + f'.tran 2p {T}\n'
        + '.measure tran ioff avg i(VDD) from=0.5n to=1.9n\n'
        + '.measure tran per trig v(obs) val={vth} td=20n rise=1 targ v(obs) val={vth} td=20n rise=5\n'
        + '.measure tran thi trig v(obs) val={vth} td=20n rise=1 targ v(obs) val={vth} td=20n fall=1\n'
        + f'.measure tran vmax max v(obs) from=20n to={T}\n'
        + f'.measure tran vmin min v(obs) from=20n to={T}\n'
        + f'.measure tran ion avg i(VDD) from=20n to={T}\n'
        + extra
        + '.end\n'
    )
    return deck

def run_batch(work_dir, jobs, netlist_path, inc_name):
    """Run all jobs sequentially inside ONE docker container (--memory 4g --cpus 2) for minimal overhead."""
    work_dir = Path(work_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    dst_inc = work_dir / inc_name
    dst_inc.write_text(Path(netlist_path).read_text())

    # Write all decks
    for j in jobs:
        d = make_deck(
            inc_name, j['corner'], j['temp'], j['v'], j['f'], j['amp'],
            cm=j.get('cm', 1.7), en_mode=j.get('en_mode', 'on'),
            cl=j.get('cl', '2p'), T=j.get('T', 40e-9), klu=True,
            probe_nodes=j.get('probe_nodes')
        )
        (work_dir / f"{j['name']}.sp").write_text(d)

    # Create runner shell script inside work_dir
    sh_lines = ['#!/bin/sh', 'export PATH=/foss/tools/bin:$PATH']
    for j in jobs:
        n = j['name']
        sh_lines.append(f'ngspice -b {n}.sp > {n}.log 2>&1 || true')
    (work_dir / 'run_all.sh').write_text('\n'.join(sh_lines) + '\n')

    t0 = time.time()
    r = subprocess.run([
        'docker', 'run', '--rm', '--network', 'none', '--memory', '4g', '--cpus', '2',
        '--user', UIDGID, '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
        '-v', f'{work_dir}:/work', '-w', '/work',
        '--entrypoint', '/bin/sh', ANALOG_IMAGE, 'run_all.sh'
    ], capture_output=True, text=True, timeout=1800)
    elapsed = time.time() - t0

    results = []
    retry_jobs = []
    for j in jobs:
        n = j['name']
        log = (work_dir / f'{n}.log').read_text(errors='replace')
        meas = {k.lower(): float(val) for k, val in MEAS_RE.findall(log)}
        klu_fail = ('doAnalyses: TRAN:  Timestep too small' in log or 'run simulation(s) aborted' in log)
        if klu_fail and not meas:
            retry_jobs.append(j)
            continue
        results.append(analyze(j, meas, solver='klu'))

    # Retry any KLU-failed decks without KLU (per KLU rule)
    if retry_jobs:
        sh2 = ['#!/bin/sh', 'export PATH=/foss/tools/bin:$PATH']
        for j in retry_jobs:
            n = j['name']
            d = make_deck(
                inc_name, j['corner'], j['temp'], j['v'], j['f'], j['amp'],
                cm=j.get('cm', 1.7), en_mode=j.get('en_mode', 'on'),
                cl=j.get('cl', '2p'), T=j.get('T', 40e-9), klu=False,
                probe_nodes=j.get('probe_nodes')
            )
            (work_dir / f'{n}_noklu.sp').write_text(d)
            sh2.append(f'ngspice -b {n}_noklu.sp > {n}_noklu.log 2>&1 || true')
        (work_dir / 'run_retry.sh').write_text('\n'.join(sh2) + '\n')
        subprocess.run([
            'docker', 'run', '--rm', '--network', 'none', '--memory', '4g', '--cpus', '2',
            '--user', UIDGID, '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
            '-v', f'{work_dir}:/work', '-w', '/work',
            '--entrypoint', '/bin/sh', ANALOG_IMAGE, 'run_retry.sh'
        ], capture_output=True, text=True, timeout=1800)
        for j in retry_jobs:
            n = j['name']
            log = (work_dir / f'{n}_noklu.log').read_text(errors='replace')
            meas = {k.lower(): float(val) for k, val in MEAS_RE.findall(log)}
            results.append(analyze(j, meas, solver='sparse_fallback'))

    # Clean up logs/decks after extracting metrics to stay lean (keep summary JSON only)
    for f in work_dir.glob('*.raw'):
        f.unlink(missing_ok=True)
    return results, round(elapsed, 2)

def analyze(j, m, solver='klu'):
    v = j['v']
    f = j['f']
    per = m.get('per')
    fo = (4.0 / per) if (per and per > 0) else None
    vmax = m.get('vmax')
    vmin = m.get('vmin')
    thi = m.get('thi')
    duty = ((thi * fo) % 1.0) if (fo and thi is not None) else None
    en_mode = j.get('en_mode', 'on')
    is_negctl = (en_mode == 'off') or (j['amp'] == 0)

    if en_mode == 'off':
        passed = bool((fo is None) and (vmax is not None and vmax < 0.05) and (abs(m.get('ion', 1.0)) < 1e-5))
    elif j['amp'] == 0:
        passed = bool((fo is None) and (vmax is not None and vmin is not None and (vmax - vmin) < 0.05))
    else:
        passed = bool(
            fo is not None
            and abs(fo / (f / 8.0) - 1.0) < 0.01
            and (vmax is not None and vmax > 0.9 * v)
            and (vmin is not None and vmin < 0.1 * v)
        )

    rec = dict(
        name=j['name'],
        group=j.get('group', 'matrix24'),
        corner=j['corner'],
        temp_c=j['temp'],
        vdd_v=v,
        f_in_ghz=round(f / 1e9, 4),
        amp_v=j['amp'],
        cm_v=j.get('cm', 1.7),
        en_mode=en_mode,
        expected_mhz=0.0 if is_negctl else round(f / 8e6, 3),
        f_out_mhz=round(fo / 1e6, 3) if fo else None,
        ratio=round(f / fo, 4) if (fo and f > 0) else None,
        duty=round(duty, 4) if duty is not None else None,
        vmin_v=round(vmin, 4) if vmin is not None else None,
        vmax_v=round(vmax, 4) if vmax is not None else None,
        i_off_ua=round(-m['ioff'] * 1e6, 3) if 'ioff' in m else None,
        i_on_ma=round(-m['ion'] * 1e3, 3) if 'ion' in m else None,
        solver=solver,
        pass_=passed,
    )
    if j.get('probe_nodes'):
        rec['probes'] = {k: round(val, 4) for k, val in m.items() if k.startswith(('vmax_', 'vmin_', 'vavg_'))}
    return rec

def build_standard_jobs():
    jobs = []
    # Exact 24-corner LO-14 matrix from run_timing.py
    for cname, f, amp in [('c_2g5', 2.5e9, 0.45), ('c_2g4_a0p3', 2.4e9, 0.30)]:
        for c in ('tt', 'ss', 'ff'):
            for t in (22, 32):
                for v in (3.15, 3.35):
                    jobs.append(dict(
                        name=f'm24_{cname}_{c}_{t}_{v:.2f}',
                        group='matrix24', corner=c, temp=t, v=v, f=f, amp=amp, cm=1.7
                    ))
    # Extended in-window & slow-die trim corners (3.15/3.30/3.50 V, -40/27/85 C, plus real QVCO swing 0.6 V)
    ext_specs = [
        ('ext_tt_27_3.30_2g45', 'tt', 27, 3.30, 2.45e9, 0.45, 1.7),
        ('ext_ss_32_3.50_2g5',  'ss', 32, 3.50, 2.50e9, 0.45, 1.7),
        ('ext_ss_32_3.50_2g4_a0p3', 'ss', 32, 3.50, 2.40e9, 0.30, 1.7),
        ('ext_ss_85_3.15_2g5',  'ss', 85, 3.15, 2.50e9, 0.45, 1.7),
        ('ext_ss_85_3.50_2g5',  'ss', 85, 3.50, 2.50e9, 0.45, 1.7),
        ('ext_ss_m40_3.15_2g5', 'ss', -40, 3.15, 2.50e9, 0.45, 1.7),
        ('ext_ss_27_3.30_2g5',  'ss', 27, 3.30, 2.50e9, 0.45, 1.7),
        ('ext_ff_m40_3.50_2g5', 'ff', -40, 3.50, 2.50e9, 0.45, 1.7),
        ('ext_ff_85_3.15_2g5',  'ff', 85, 3.15, 2.50e9, 0.45, 1.7),
        ('ext_tt_85_3.15_2g5',  'tt', 85, 3.15, 2.50e9, 0.45, 1.7),
        ('ext_ss_32_3.15_qvcoswing', 'ss', 32, 3.15, 2.45e9, 0.60, 1.66),
        ('ext_ss_32_3.50_qvcoswing', 'ss', 32, 3.50, 2.45e9, 0.60, 1.66),
    ]
    for name, c, t, v, f, amp, cm in ext_specs:
        jobs.append(dict(name=name, group='extended', corner=c, temp=t, v=v, f=f, amp=amp, cm=cm))

    # Negative controls
    jobs.append(dict(name='negctl_en0_tt_27_3.30', group='negctl', corner='tt', temp=27, v=3.30, f=2.45e9, amp=0.45, cm=1.7, en_mode='off'))
    jobs.append(dict(name='negctl_0mv_tt_27_3.30', group='negctl', corner='tt', temp=27, v=3.30, f=2.45e9, amp=0.0, cm=1.7, en_mode='on'))
    return jobs

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('netlist')
    ap.add_argument('outdir')
    ap.add_argument('--label', default='shipped_rc')
    ap.add_argument('--subset', choices=('all', 'conly_cmp'), default='all')
    a = ap.parse_args()
    jobs = build_standard_jobs()
    if a.subset == 'conly_cmp':
        keep = {
            'm24_c_2g5_tt_22_3.15', 'm24_c_2g5_tt_32_3.35',
            'm24_c_2g5_ss_22_3.15', 'm24_c_2g5_ss_32_3.15',
            'm24_c_2g5_ss_22_3.35', 'm24_c_2g5_ss_32_3.35',
            'm24_c_2g4_a0p3_ss_22_3.15', 'm24_c_2g4_a0p3_ss_32_3.15',
            'm24_c_2g4_a0p3_ss_22_3.35', 'm24_c_2g4_a0p3_ss_32_3.35',
            'ext_ss_32_3.50_2g5', 'ext_ss_32_3.15_qvcoswing',
            'negctl_en0_tt_27_3.30', 'negctl_0mv_tt_27_3.30',
        }
        jobs = [j for j in jobs if j['name'] in keep]
    res, elapsed = run_batch(a.outdir, jobs, a.netlist, 'dut.spice')
    m24 = [r for r in res if r['group'] == 'matrix24']
    ext = [r for r in res if r['group'] == 'extended']
    neg = [r for r in res if r['group'] == 'negctl']
    summary = dict(
        label=a.label,
        netlist=str(a.netlist),
        elapsed_s=elapsed,
        matrix24_pass=sum(1 for r in m24 if r['pass_']),
        matrix24_total=len(m24),
        extended_pass=sum(1 for r in ext if r['pass_']),
        extended_total=len(ext),
        negctl_pass=sum(1 for r in neg if r['pass_']),
        negctl_total=len(neg),
        failures=[r for r in res if not r['pass_']],
        results=res,
    )
    out_json = Path(a.outdir) / f'{a.label}_summary.json'
    out_json.write_text(json.dumps(summary, indent=2) + '\n')
    print(f"[{a.label}] elapsed={elapsed}s | m24={summary['matrix24_pass']}/{summary['matrix24_total']} | ext={summary['extended_pass']}/{summary['extended_total']} | negctl={summary['negctl_pass']}/{summary['negctl_total']}")
    for r in summary['failures']:
        print(f"  FAIL: {r['name']} -> f_out={r['f_out_mhz']} MHz, swing=[{r['vmin_v']}, {r['vmax_v']}] V, i_on={r['i_on_ma']} mA")
