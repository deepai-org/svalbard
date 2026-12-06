"""WRX-01 v5 item 2, test A: which sample pairs does each vote of the v4 bench's PD stand-in really XOR?

The v4 closed-loop bench (svalbard-v4s scratch/v4/wrx01/cl4.py, build(), the `dig` list) forms the Alexander votes in
SPICE behavioural switches from the 8 sampler outputs d0 e0 d1 e1 d2 e2 d3 e3 (CKP0..7).  Here that retiming/vote
network is copied verbatim (VARIANT=v4) and driven with ideal clocks (ring 625 MHz, CKPk rising at k*T/8, QCK = CKP0)
and ideal sampler outputs that carry an INDEPENDENT random bit per sample slot (cycle m, slot k), valid CQR-like 80 ps
after the CKPk rise and held one ring cycle.  Each vote waveform is read one ring cycle apart at the output of the
lat-3 chain and correlated against XOR(slot a of cycle m+i, slot b of cycle m+j) for all candidate pairs: the pair with
100 % agreement is the pair the vote actually compares.  Silicon (capture.py pd()): UPk = slot 2k ^ 2k+1, DNk = 2k+1 ^
2k+2 of the SAME aligned octet, DN3 = previous-cycle slot 7 ^ slot 0 (adjacent in time).
VARIANT=fix: same network but the first-half samples (d0..e1) wait one extra qck-high latch so all 8 c-stage values
come from one octet, and pe3 is the previous cycle's ce3 = what pd() does (the negative control / bench fix).
"""
import sys, subprocess, itertools, json
from pathlib import Path
import numpy as np

H = Path(__file__).resolve().parent
VDD = 3.3
T = 1.6e-9
NCYC = 120
names = ('d0', 'e0', 'd1', 'e1', 'd2', 'e2', 'd3', 'e3')


def deck(variant, bits):
    L = ['* pipe probe ' + variant]
    for k in range(8):
        L.append(f'VCK{k} ckp{k} 0 PULSE(0 {VDD} {k * T / 8 + T:.4e} 20p 20p {T / 2 - 20e-12:.4e} {T:.4e})')
    L.append(f'BCKQ qck 0 V=v(ckp0)')
    for k, n in enumerate(names):
        pts = [(0, 0)]
        for m in range(NCYC):
            t = T + m * T + k * T / 8 + 80e-12
            v = VDD * bits[m, k]
            pts += [(t, pts[-1][1]), (t + 30e-12, v)]
        L.append(f'V{n} {n} 0 PWL(' + ' '.join(f'{a:.5e} {b:g}' for a, b in pts) + ')')
    L.append('VVEN ven 0 1')
    # ---- verbatim from cl4.py build() (dig), lat = 3 ----
    dig = ['.model swa sw vt=1.65 vh=0.2 ron=500 roff=1e12', f'BQB qckb 0 V={VDD}-v(qck)']
    th = VDD / 2
    for i, n in enumerate(names):
        ck = 'qckb' if i < 4 else 'qck'
        dig += [f'SH{n} {n} h{n} {ck} 0 swa', f'CH{n} h{n} 0 20f']
        if variant == 'fix' and i < 4:
            # fix: the first-half samples wait one more qck-high latch so the c-stage holds ONE aligned octet
            dig += [f'BG{n} hb{n} 0 V=v(h{n})', f'SG{n} hb{n} g{n} qck 0 swa', f'CG{n} g{n} 0 20f']
            dig += [f'BX{n} x{n} 0 V=1/(1+exp(-8*(v(g{n})-{th})))', f'SC{n} x{n} c{n} qckb 0 swa', f'CC{n} c{n} 0 20f']
            continue
        dig += [f'BX{n} x{n} 0 V=1/(1+exp(-8*(v(h{n})-{th})))',
                f'SC{n} x{n} c{n} qckb 0 swa', f'CC{n} c{n} 0 20f']
    dig += ['SPe3 ce3 pe3 qck 0 swa', 'CPe3 pe3 0 20f']
    X = lambda a, b: f'(v({a})+v({b})-2*v({a})*v({b}))'
    votes = {'up0': X('cd0', 'ce0'), 'dn0': X('ce0', 'cd1'), 'up1': X('cd1', 'ce1'), 'dn1': X('ce1', 'cd2'),
             'up2': X('cd2', 'ce2'), 'dn2': X('ce2', 'cd3'), 'up3': X('cd3', 'ce3'), 'dn3': X('pe3', 'cd0')}
    for v, expr in votes.items():
        dig += [f'BR{v} r{v} 0 V=v(ven)*({expr})', f'SV{v} r{v} v{v}_0 qckb 0 swa', f'CV{v} v{v}_0 0 20f']
        prev = f'v{v}_0'
        for j in range(3):
            dig += [f'SM{v}_{j} {prev} m{v}_{j} qck 0 swa', f'CM{v}_{j} m{v}_{j} 0 20f',
                    f'SS{v}_{j} m{v}_{j} v{v}_{j + 1} qckb 0 swa', f'CS{v}_{j} v{v}_{j + 1} 0 20f']
            prev = f'v{v}_{j + 1}'
        dig += [f'BD{v} {v}r 0 V={VDD}/(1+exp(-20*(v({prev})-0.5)))', f'RD{v} {v}r {v} 1k', f'CD{v} {v} 0 50f']
    # ---- end verbatim ----
    L += dig
    vn = list(votes)
    L += ['.control', f'tran 5p {T * (NCYC + 2):.4e}', 'set wr_singlescale',
          'wrdata tran.txt ' + ' '.join(f'v({v})' for v in vn) + ' ' + ' '.join(f'v(r{v})' for v in vn), '.endc', '.end']
    return '\n'.join(L), vn


def prbs7(n):
    s, out = [1, 0, 1, 1, 0, 1, 0], []
    for _ in range(n):
        b = s[6] ^ s[5]; s = [b] + s[:6]; out.append(b)
    return np.array(out)


def stim(mode, seed=1):
    """rand: independent bit per slot (pairing probe).  late/early: PRBS7 line, 4 bits per ring cycle, edge slot k of
    bit n reads bit n+1 (clock late: the edge sample falls after the transition) or bit n (clock early)."""
    if mode == 'rand':
        return np.random.default_rng(seed).integers(0, 2, size=(NCYC, 8))
    b = prbs7(4 * NCYC + 1)
    bits = np.zeros((NCYC, 8), int)
    for m in range(NCYC):
        for k in range(4):
            n = 4 * m + k
            bits[m, 2 * k] = b[n]
            bits[m, 2 * k + 1] = b[n + 1] if mode == 'late' else b[n]
    return bits


def run(variant, mode='rand'):
    bits = stim(mode)
    work = H / 'runs' / f'probe_{variant}_{mode}'
    work.mkdir(parents=True, exist_ok=True)
    d, vn = deck(variant, bits)
    (work / 'tb.cir').write_text(d)
    subprocess.run(['nice', '-n', '10', 'ngspice', '-b', 'tb.cir'], cwd=work, capture_output=True, check=True)
    w = np.loadtxt(work / 'tran.txt')
    t = w[:, 0]
    sel = t > 12 * T
    out = {}
    for iv, v in enumerate(vn):
        y = w[:, 1 + iv]                 # vote output (after the lat-3 chain)
        r = w[:, 1 + len(vn) + iv]       # raw XOR before the chain, sampled where SV opens (qck rise = CKP0 rise)
        ts = T + np.arange(NCYC) * T - 10e-12
        s = (np.interp(ts, t, r) > 0.5).astype(int)
        o = dict(vote_activity=float(np.mean(y[sel])) / VDD, raw_xor_activity=float(np.mean(s[12:])))
        if mode == 'rand':
            best = None
            ms = np.arange(12, NCYC - 1)
            for (ka, kb) in itertools.product(range(8), range(8)):
                for oa in range(-3, 1):
                    for ob in range(-3, 1):
                        if (oa, ka) >= (ob, kb):
                            continue
                        pred = bits[ms + oa, ka] ^ bits[ms + ob, kb]
                        agree = float(np.mean(pred == s[ms]))
                        if best is None or agree > best[0]:
                            best = (agree, oa, ka, ob, kb)
            agree, oa, ka, ob, kb = best
            gap = (ob * 8 + kb) - (oa * 8 + ka)
            o.update(pair_agree=agree, a=f'{names[ka]}[m{oa:+d}]', b=f'{names[kb]}[m{ob:+d}]', gap_half_ui=gap,
                     adjacent=gap == 1)
        out[v] = o
    return out


if __name__ == '__main__':
    res = {f'{v}_{m}': run(v, m) for v in ('v4', 'fix') for m in ('rand', 'late', 'early')}
    print(json.dumps(res, indent=1))
    (H / 'probe.json').write_text(json.dumps(res, indent=1))
