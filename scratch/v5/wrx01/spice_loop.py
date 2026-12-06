"""WRX-01 v5 item 2, test C: the v4 bench's PD stand-in (behavioural samplers + retiming/vote network, verbatim from
svalbard-v4s scratch/v4/wrx01/cl4.py, SAMP=beh, lat 3, CQR 2k) closed around an IDEAL behavioural VCO, with no
pt_cdr / pt_pll_ring / pt_ptrim circuit at all.  Vote gains are the v4 measured ones (votediff.json, tt): proportional
+1290 / -950 ppm per active UP / DN leg, integral 3 ppm per vote per ring cycle.  Line 2.5 Gb/s +300 ppm PRBS7, 200 mVppd.
VARIANT v4  = the v4 network as is.
VARIANT fix = the same network with one extra qck-high latch on d0..e1 so the vote XORs see one aligned octet and
              pe3 is the previous cycle's e3 (= silicon capture.py pd() pairing; probe.json fix_*).
If v4 runs away slow from small/negative residuals here and fix does not, the v4 runaway is a bench artifact.
usage: spice_loop.py <variant> <res_ppm> [swap|open]"""
import sys, json, subprocess, time
from pathlib import Path
import numpy as np

H = Path(__file__).resolve().parent
VDD = 3.3
RATE = 2.5e9
F0 = RATE / 4
LINE_PPM = 300
KUP, KDN, KINT = 1290e-6, 950e-6, 3e-6
T = 0.8e-6
TVOTE = 20e-9
names = ('d0', 'e0', 'd1', 'e1', 'd2', 'e2', 'd3', 'e3')


def prbs7(n):
    s, out = [1, 0, 1, 1, 0, 1, 0], []
    for _ in range(n):
        b = s[6] ^ s[5]; s = [b] + s[:6]; out.append(b)
    return out


def deck(variant, res_ppm, neg=None):
    line = RATE * (1 + LINE_PPM * 1e-6)
    nb = int(T * line) + 8
    lf = prbs7(nb)
    t0 = 0.37 / line
    edges = [t0 + i / line for i in range(nb)]
    vd = 0.2
    pp, pn = [(0, 1.0 + (vd / 2 if lf[0] else -vd / 2))], [(0, 1.0 - (vd / 2 if lf[0] else -vd / 2))]
    for i in range(1, nb):
        if lf[i] == lf[i - 1]:
            continue
        v = vd / 2 if lf[i] else -vd / 2
        pp += [(edges[i], 1.0 - v), (edges[i] + 30e-12, 1.0 + v)]
        pn += [(edges[i], 1.0 + v), (edges[i] + 30e-12, 1.0 - v)]
    pwl = lambda pts: 'PWL(' + ' '.join(f'{a:.6e} {b:.4g}' for a, b in pts) + ')'
    L = [f'* spice_loop {variant} {res_ppm} {neg}', f'VIP inp 0 {pwl(pp)}', f'VIN inn 0 {pwl(pn)}',
         f'VVEN ven 0 PWL(0 0 {TVOTE:.4e} 0 {TVOTE + 1e-9:.4e} 1)']
    # ideal VCO: phase node in cycles (1 F, current = frequency in units of F0 cycles/s scaled by 1e-9 -> ns time base)
    ppm_expr = (f'{(res_ppm + LINE_PPM) * 1e-6:.6e}+v(integ)'
                f'+{KUP:.4e}*(v(up0)+v(up1)+v(up2)+v(up3))/{VDD}-{KDN:.4e}*(v(dn0)+v(dn1)+v(dn2)+v(dn3))/{VDD}')
    L += [f'BPH 0 ph I={F0:.6e}*1e-9*(1+{ppm_expr})', 'CPH ph 0 1e-9', '.ic v(ph)=0',
          # integral: KINT per active vote per ring cycle
          f'BIN 0 integ I={KINT:.4e}*{F0:.6e}*1e-9*((v(up0)+v(up1)+v(up2)+v(up3))-(v(dn0)+v(dn1)+v(dn2)+v(dn3)))/{VDD}',
          'CIN integ 0 1e-9', '.ic v(integ)=0']
    for k in range(8):
        L.append(f'BCK{k} ckp{k} 0 V={VDD / 2}*(1+tanh(40*sin(6.283185307*(v(ph)-{k / 8}))))')
    # ---- verbatim cl4.py build(): SAMP=beh samplers, CQR=2k ----
    beh = ['.model swb sw vt=%g vh=0.1 ron=200 roff=1e12' % (VDD / 2), 'BCKQ qck 0 V=v(ckp0)']
    for i, n in enumerate(names):
        beh += [f'BS{n} s{n} 0 V={VDD}/(1+exp(-200*(v(inp)-v(inn))))', f'BNC{n} nck{n} 0 V={VDD}-v(ckp{i})',
                f'SM{n} s{n} m{n} nck{n} 0 swb', f'CMM{n} m{n} 0 20f',
                f'BMB{n} mb{n} 0 V=v(m{n})', f'SL{n} mb{n} {n}r ckp{i} 0 swb', f'CSL{n} {n}r 0 20f',
                f'R{n}o {n}r {n} 2k', f'C{n}o {n} 0 40f']
    L += beh
    dig = ['.model swa sw vt=1.65 vh=0.2 ron=500 roff=1e12', f'BQB qckb 0 V={VDD}-v(qck)']
    th = VDD / 2
    for i, n in enumerate(names):
        ck = 'qckb' if i < 4 else 'qck'
        dig += [f'SH{n} {n} h{n} {ck} 0 swa', f'CH{n} h{n} 0 20f']
        src = f'h{n}'
        if variant == 'fix' and i < 4:
            dig += [f'BG{n} hb{n} 0 V=v(h{n})', f'SG{n} hb{n} g{n} qck 0 swa', f'CG{n} g{n} 0 20f']
            src = f'g{n}'
        dig += [f'BX{n} x{n} 0 V=1/(1+exp(-8*(v({src})-{th})))', f'SC{n} x{n} c{n} qckb 0 swa', f'CC{n} c{n} 0 20f']
    dig += ['SPe3 ce3 pe3 qck 0 swa', 'CPe3 pe3 0 20f']
    X = lambda a, b: f'(v({a})+v({b})-2*v({a})*v({b}))'
    votes = {'up0': X('cd0', 'ce0'), 'dn0': X('ce0', 'cd1'), 'up1': X('cd1', 'ce1'), 'dn1': X('ce1', 'cd2'),
             'up2': X('cd2', 'ce2'), 'dn2': X('ce2', 'cd3'), 'up3': X('cd3', 'ce3'), 'dn3': X('pe3', 'cd0')}
    if neg == 'swap':
        votes = {('dn' if v.startswith('up') else 'up') + v[2]: e for v, e in votes.items()}
    for v, expr in votes.items():
        dig += [f'BR{v} r{v} 0 V=v(ven)*({expr})', f'SV{v} r{v} v{v}_0 qckb 0 swa', f'CV{v} v{v}_0 0 20f']
        prev = f'v{v}_0'
        for j in range(3):
            dig += [f'SM{v}_{j} {prev} m{v}_{j} qck 0 swa', f'CM{v}_{j} m{v}_{j} 0 20f',
                    f'SS{v}_{j} m{v}_{j} v{v}_{j + 1} qckb 0 swa', f'CS{v}_{j} v{v}_{j + 1} 0 20f']
            prev = f'v{v}_{j + 1}'
        out = '0' if neg == 'open' else f'{VDD}/(1+exp(-20*(v({prev})-0.5)))'
        dig += [f'BD{v} {v}r 0 V={out}', f'RD{v} {v}r {v} 1k', f'CD{v} {v} 0 50f']
    # ---- end verbatim ----
    L += dig
    L += ['.option method=gear maxord=2 reltol=2e-3 vntol=1e-5 abstol=1e-10', '.control',
          f'tran 5p {T:.4e} 0 4p uic', 'set wr_singlescale',
          'let sup = v(up0)+v(up1)+v(up2)+v(up3)', 'let sdn = v(dn0)+v(dn1)+v(dn2)+v(dn3)',
          'wrdata tran.txt v(ph) v(integ) sup sdn', '.endc', '.end']
    return '\n'.join(L), edges, line


def run(variant, res_ppm, neg=None):
    name = f'loop_{variant}_{res_ppm:+d}' + (f'_{neg}' if neg else '')
    work = H / 'runs' / name
    work.mkdir(parents=True, exist_ok=True)
    d, edges, line = deck(variant, res_ppm, neg)
    (work / 'tb.cir').write_text(d)
    t0 = time.time()
    subprocess.run(['nice', '-n', '10', 'ngspice', '-b', 'tb.cir'], cwd=work, capture_output=True)
    w = np.loadtxt(work / 'tran.txt')
    t, ph = w[:, 0], w[:, 1]
    # ring frequency vs line/4 over windows (ppm); sample phase of CKP0 (ph integer crossings) vs the data grid
    def fwin(a, b):
        sel = (t >= a) & (t <= b)
        return (np.polyfit(t[sel], ph[sel], 1)[0] / (line / 4) - 1) * 1e6
    tc = np.interp(np.arange(1, int(ph[-1])), ph, t)     # CKP0 rising edges (ph integer, sin crosses up at ph=k)
    phase = ((tc - edges[0]) * line) % 1.0
    late = tc > T / 2
    pe = phase[late]
    ang = float(np.angle(np.mean(np.exp(2j * np.pi * pe))) / (2 * np.pi) % 1.0)
    dev = ((pe - ang + 0.5) % 1.0) - 0.5
    selw = t > T / 2
    r = dict(case=name, variant=variant, res_ppm=res_ppm, neg=neg,
             f_start_ppm=round(fwin(2e-9, TVOTE), 1), f_end_ppm=round(fwin(T / 2, T), 1),
             sample_phase_mean_ui=round(ang, 3), sample_phase_pkpk_ui=round(float(np.ptp(dev)), 3),
             up_activity=round(float(np.mean(w[selw, 3])) / VDD, 3), dn_activity=round(float(np.mean(w[selw, 4])) / VDD, 3),
             integ_end_ppm=round(float(w[-1, 2]) * 1e6, 1), runtime_s=round(time.time() - t0))
    r['locked'] = bool(abs(r['f_end_ppm']) < 300 and r['sample_phase_pkpk_ui'] < 0.35
                       and 0.25 <= r['sample_phase_mean_ui'] <= 0.75)   # centred: >= 0.25 UI from the data edge
    (work / 'result.json').write_text(json.dumps(r, indent=1))
    print(json.dumps(r), flush=True)
    return r


if __name__ == '__main__':
    a = sys.argv[1:]
    run(a[0], int(a[1]), a[2] if len(a) > 2 else None)
