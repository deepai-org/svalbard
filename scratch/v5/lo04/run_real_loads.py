#!/usr/bin/env python3
"""Self-contained real-load extracted R+C QVCO bench (in-tree under /home/ubuntu/svalbard-v5b-qvco).
Uses real origin/main extracted loads: lo_ext, lo_mmd, lo_mmd_qdum, lo_obs + topc9g + route C
+ parameterized spiral (any L scale in +/-15% and any Q in 1.0..8.4)."""
import hashlib, json, math, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path('/home/ubuntu/svalbard-v5b-qvco')
TIMING = REPO / 'projects/programmable_transceiver_platform/analog/timing'
GEN = TIMING / 'generated'
sys.path.insert(0, str(TIMING))
sys.path.insert(0, str(TIMING / 'lcvco'))
import timing_flow as tf
import run_timing as rt
import run_loop as rl_loop
import run_lcvco as rlc
import run_qvco_r5_ext as rx

SPIRAL_SRC = (TIMING / 'lcvco/spiral.spice').read_text()

# Exact topc9g from v4 (pt_lc_qvco5_core channel parasitic C; identical in v5 since tracks/bus unchanged!)
TOPC9G = {
    "gnd": {"qn": 17.07, "ip": 21.72, "in": 18.73, "qp": 11.28},
    "mut": {"in-qn": 0.27, "in-qp": 11.47, "ip-in": 11.49, "qp-qn": 11.49, "ip-qn": 0.28, "ip-qp": 0.26}
}

def make_spiral_spice(qt, ls_scale=1.0, sub_mode='worst', f=2.45e9):
    base = 'pt_spiral_lowq' if sub_mode == 'worst' else 'pt_spiral'
    b = re.search(rf'(\* {base}:.*?\.ends {base}\n)', SPIRAL_SRC, re.S).group(1)
    v = {k: float(re.search(rf'^{k} \S+ \S+ ([0-9.e+-]+)', b, re.M).group(1).rstrip('nf'))
         for k in ('LS', 'RS', 'CS', 'COXA', 'RSIA', 'CSIA')}
    def zdiff(m):
        w = 2 * math.pi * f
        zs = 1j * w * v['LS'] * ls_scale * 1e-9 + v['RS'] * m
        ys = 1 / zs + 1j * w * v['CS'] * 1e-15
        zsh = 1 / (1j * w * v['COXA'] * 1e-15) + 1 / (1 / v['RSIA'] + 1j * w * v['CSIA'] * 1e-15)
        return 1 / (ys + 1 / (2 * zsh))
    if qt is None:
        # Nominal unmodified spiral with ls_scale
        ls = v['LS'] * ls_scale
        z = zdiff(1.0)
        nb = re.sub(r'^LS A M \S+', f'LS A M {ls:.4f}n', b, flags=re.M)
        nb = re.sub(rf'\b{base}\b', 'pt_spiral', nb)
        return nb, dict(ls_nh=ls, rs_ohm=v['RS'], q_eff=z.imag/z.real, rp_ohm=(z.real**2+z.imag**2)/z.real)
    lo, hi = 0.05, 25.0
    for _ in range(60):
        m = (lo + hi) / 2
        z = zdiff(m)
        lo, hi = (m, hi) if (z.imag / z.real) > qt else (lo, m)
    ls = v['LS'] * ls_scale
    rs = v['RS'] * m
    z = zdiff(m)
    nb = re.sub(r'^LS A M \S+', f'LS A M {ls:.4f}n', b, flags=re.M)
    nb = re.sub(r'^RS M B \S+', f'RS M B {rs:.4f}', nb, flags=re.M)
    nb = re.sub(rf'\b{base}\b', 'pt_spiral', nb)
    return nb, dict(ls_nh=ls, rs_ohm=rs, q_eff=z.imag/z.real, rp_ohm=(z.real**2+z.imag**2)/z.real)

def prepare_loads(wd, vdie, n=48, obs_en=0, mmd_en=1):
    t = rt.rg_wrap_locml((GEN / 'lo_ext.ext.spice').read_text())
    (wd / 'lo_ext.spice').write_text(tf.uniquify_subckts(t, 'loext', keep=('pt_lo_ext', 'ct_locml', 'ct_locml_core')))
    mt = (GEN / 'lo_mmd.ext.spice').read_text()
    (wd / 'mmd.spice').write_text(tf.uniquify_subckts(mt, 'mmd', keep=('pt_lo_mmd',)))
    (wd / 'qdum.spice').write_text(tf.uniquify_subckts((GEN / 'lo_mmd_qdum.ext.spice').read_text(), 'qd', keep=('pt_lo_mmd_qdum',)))
    (wd / 'obs.spice').write_text(tf.uniquify_subckts((GEN / 'lo_obs.ext.spice').read_text(), 'ob', keep=('pt_lo_obs',)))
    s = '.include lo_ext.spice\n.include mmd.spice\n.include qdum.spice\n.include obs.spice\n'
    s += f'VDIE vdie 0 {vdie}\nVEXT ext 0 0\nVINT int 0 {vdie}\nVMEN men 0 {vdie * mmd_en}\nVQEN qen 0 {vdie * mmd_en}\nVOEN oen 0 {vdie * obs_en}\n'
    s += ''.join(f'RP{x} pad{x} 0 50\nCP{x} pad{x} 0 1p\n' for x in ('ip', 'in', 'qp', 'qn'))
    s += ''.join(f'XRX{x} rxd lo{x} rxs 0 nfet_03v3 w=5u l=0.28u m=12\nXTX{x} txd lo{x} txs 0 nfet_03v3 w=10u l=0.28u m=4\nCW{x} lo{x} 0 22f\n'
                 for x in ('ip', 'in', 'qp', 'qn'))
    s += f'VRXD rxd 0 {vdie / 2}\nVRXS rxs 0 {vdie / 2}\nVTXD txd 0 2.5\nVTXS txs 0 1.0\n'
    s += 'XLE padip padin padqp padqn ip in qp qn ext int 0 loip loin loqp loqn atbvb vdie 0 pt_lo_ext\n'
    s += ''.join(f'VN{k} n{k} 0 {vdie * b}\n' for k, b in enumerate(rl_loop.nbits(n)))
    s += 'XMMD ip in men n0 n1 n2 n3 n4 n5 fb vdie 0 pt_lo_mmd\nCFB fb 0 50f\n'
    s += 'XQD qp qn qen qdp qdn vdie 0 pt_lo_mmd_qdum\n'
    s += 'XOI ip in oen obsi vdie 0 pt_lo_obs\nXOQ qp qn 0 obsq vdie 0 pt_lo_obs\nCOB obsi 0 2p\n'
    return s

def run_ng_polite(wd, name, deck, timeout=3600):
    (wd / f'{name}.spice').write_text(deck)
    cmd = ['nice', '-n', '10', 'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '6g',
           '--user', f'{os.getuid()}:{os.getgid()}', '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
           '--entrypoint', '/bin/bash', '-v', f'{wd}:/work', '-w', '/work', tf.ANALOG_IMAGE,
           '-lc', f'ngspice -b {name}.spice > {name}.log 2>&1']
    subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    log = (wd / f'{name}.log').read_text(errors='replace')
    solver = 'klu' if '.options klu' in deck else 'default'
    OPFAIL = ('operating point could not be simulated', 'Timestep too small', 'Transient op failed')
    if solver == 'klu' and any(k in log for k in OPFAIL):
        (wd / f'{name}.klu.log').write_text(log)
        (wd / f'{name}.spice').write_text(deck.replace('.options klu\n', ''))
        subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        log = (wd / f'{name}.log').read_text(errors='replace')
        solver = 'default'
    meas = {}
    for line in log.splitlines():
        m = re.match(r'^\s*([a-z_][a-z0-9_]*)\s*=\s*([-+0-9.eE]+)', line)
        if m and not line.strip().startswith('Error'):
            meas[m.group(1)] = float(m.group(2))
    failed = [l.strip() for l in log.splitlines() if 'failed' in l.lower() and 'measure' in l.lower()]
    meas['_errors'] = [l.strip() for l in log.splitlines() if l.strip().lower().startswith('error')][:5] + failed[:5]
    meas['_solver'] = solver
    return meas

def run_case(out_root, rfwork, case):
    t0 = time.time()
    lab = case['label']
    wd = Path(out_root) / lab
    if (wd / 'result.json').exists():
        return json.loads((wd / 'result.json').read_text())
    if wd.exists():
        shutil.rmtree(wd)
    wd.mkdir(parents=True)
    proc_dir = Path(out_root) / '_proc'
    proc_dir.mkdir(exist_ok=True)
    cw = case.get('cw', 1.0)
    rser = case.get('rser', 0.0)
    fn = f'rf_{Path(rfwork).name}_RC_cw{cw:g}_rs{rser:g}.spice'
    if not (proc_dir / fn).exists():
        rx.SIM = proc_dir
        fn = rx.processed(rfwork, 'RC', cw, rser)
    shutil.copy(proc_dir / fn, wd / fn)
    sp_txt, sp_info = make_spiral_spice(case.get('qt'), case.get('ls_scale', 1.0), case.get('sub_mode', 'worst'))
    (wd / 'spiral_case.spice').write_text(sp_txt)
    pn = rx.ports(rfwork, 'RC')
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
    vdie = case['vdie']
    vq = case['vq']
    code = case['band']
    vt = case['vt']
    ib = case.get('ib', 10.0)
    en = case.get('en', 1)
    cmlsel = case.get('cmlsel', 0)
    xnb_w = case.get('xnb_w', 1.44)
    xnb_l = case.get('xnb_l', 1.0)
    T = case.get('T', 35e-9)
    td = T - 6e-9
    bits = ''.join(f'VB{k} b{k} 0 {vdie if (code >> k) & 1 else 0}\n' for k in range(4))
    cf = 15.0 * cw
    ld = prepare_loads(wd, vdie, n=48) if case.get('real_loads', True) else ''
    par = ''
    for x, val in TOPC9G['gnd'].items():
        par += f'CTG{x} {x} 0 {val * cw}f\n'
    for (a, b), val in ((k.split('-'), vv) for k, vv in TOPC9G['mut'].items()):
        par += f'CTM{a}{b} {a} {b} {val * cw}f\n'
    route = case.get('route', 40.0)
    if route:
        par += ''.join(f'CRT{x} {x} 0 {route}f\n' for x in ('ip', 'in', 'qp', 'qn'))
    # If en=0, clamp ibias to 0 (matches XNBC pull-down in aux!)
    ib_blk = (f'IB vdd ibias {ib}u\nXNB ibias ibias 0 0 nfet_03v3 w={xnb_w}u l={xnb_l}u\n'
              if en else 'VIB0 ibias 0 0\n')
    deck = rlc.hdr(case['corner'], case['temp']) + f""".include spiral_case.spice
.include {fn}
VDD vdd 0 {vq}
VDDB vddb 0 {vdie}
VCS cmlsel 0 {vdie if cmlsel else 0}
VT vt 0 {vt}
{ib_blk}VENB enb 0 {0 if en else vdie}
{bits}{xline}
""" + ''.join(f'RF{x} {x} l{x} 0.5\nCF{x} l{x} 0 {cf}f\n' for x in ('ip', 'in', 'qp', 'qn')) + f"""XLI lip lin 0 pt_spiral
XLQ lqp lqn 0 pt_spiral
XBP ip preb enb vddb 0 pt_lc_acinv
XBP2 preb pre vddb 0 pt_lc_inv1
XBD1 in dd1 enb vddb 0 pt_lc_acinv
XBD2 qp dd2 enb vddb 0 pt_lc_acinv
XBD3 qn dd3 enb vddb 0 pt_lc_acinv
CLP pre 0 30f
EDI di 0 ip in 1
EDQ dq 0 qp qn 1
IK ip in pulse(0 200u 0.2n 50p 50p 0.3n 1)
{ld}{par}.tran 2p {T}
.measure tran per trig v(di) val=0 td={td} rise=1 targ v(di) val=0 td={td} rise=11
.measure tran tiq trig v(di) val=0 td={td} rise=1 targ v(dq) val=0 td={td} rise=1
.measure tran dimax max v(di) from={td} to={T}
.measure tran dqmax max v(dq) from={td} to={T}
.measure tran dimax_mid max v(di) from={td - 10e-9} to={td - 6e-9}
.measure tran ipavg avg v(ip) from={td} to={T}
.measure tran icore avg i(VDD) from={td} to={T}
.measure tran lomax max v(loip) from={td} to={T}
.measure tran lomin min v(loip) from={td} to={T}
.end
"""
    m = run_ng_polite(wd, 'q', deck, timeout=3600)
    fo = 10 / m['per'] if m.get('per') else None
    ph = ((m['tiq'] * fo * 360 + 180) % 360 - 180) if fo and m.get('tiq') is not None else None
    amp = m.get('dimax') or 0.0
    osc = bool(fo and amp > 0.4 and abs(abs(ph or 0) - 90) < 12)
    res = dict(label=lab, case=case, spiral=sp_info, f_hz=fo, q_minus_i_deg=ph,
               diff_peak_i_v=m.get('dimax'), diff_peak_q_v=m.get('dqmax'),
               diff_peak_mid_v=m.get('dimax_mid'), cm_v=m.get('ipavg'),
               i_qvco_ma=(-m['icore']*1e3 if m.get('icore') is not None else None),
               lo_vpp_v=(m['lomax']-m['lomin'] if m.get('lomax') is not None and m.get('lomin') is not None else None),
               oscillates=osc, solver=m.get('_solver'), errors=m.get('_errors'),
               wall_s=round(time.time() - t0, 1))
    (wd / 'result.json').write_text(json.dumps(res, indent=2, default=str) + '\n')
    print(f"[REAL_LOAD] {lab:22s}: osc={str(osc):5s} f={(fo or 0)/1e9:.4f}GHz VpkI={amp:.3f}V "
          f"QI={ph if ph is not None else 0:.2f}deg I={res['i_qvco_ma'] or 0:.1f}mA "
          f"LOvpp={res['lo_vpp_v'] or 0:.2f}V ({res['wall_s']}s)", flush=True)
    return res

if __name__ == '__main__':
    rfw = sys.argv[1]
    out_root = Path(sys.argv[2])
    out_root.mkdir(parents=True, exist_ok=True)
    # Pre-process RC netlists sequentially before parallel fanout
    proc_dir = out_root / '_proc'
    proc_dir.mkdir(exist_ok=True)
    rx.SIM = proc_dir
    for cw, rser in ((1.0, 0.0), (1.15, 5.0), (0.90, 5.0)):
        rx.processed(rfw, 'RC', cw, rser)

    cases = [
        dict(label='SS_b0_L115_Q35',  corner='ss', temp=32, vdie=3.50, vq=2.756, band=0,  vt=2.31, qt=3.5, ls_scale=1.15, sub_mode='worst', cw=1.15, rser=5.0, route=40.0, T=35e-9),
        dict(label='SS_b15_L85_Q35',  corner='ss', temp=32, vdie=3.50, vq=2.756, band=15, vt=0.30, qt=3.5, ls_scale=0.85, sub_mode='worst', cw=0.90, rser=5.0, route=0.0,  T=35e-9),
        dict(label='TT_b6_L100_Q35',  corner='tt', temp=27, vdie=3.30, vq=2.765, band=6,  vt=1.40, qt=3.5, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=0.0, route=40.0, T=35e-9),
        dict(label='SS_b6_L100_Q20',  corner='ss', temp=32, vdie=3.50, vq=2.756, band=6,  vt=1.40, qt=2.0, ls_scale=1.00, sub_mode='worst', cw=1.00, rser=5.0, route=40.0, T=35e-9),
    ]
    with ThreadPoolExecutor(max_workers=4) as ex:
        res = list(ex.map(lambda c: run_case(out_root, rfw, c), cases))
    (out_root / 'summary.json').write_text(json.dumps(res, indent=2, default=str) + '\n')
