"""WRX-01 v5 item 2, test B: cycle-level bang-bang CDR loop with the v4 bench's measured loop gains, run with the
v4 stand-in vote pairing (dn1 = e1 ^ d2 of the PREVIOUS cycle, dn3 = e3 two cycles back ^ d0: probe.json) and with
the silicon pairing (capture.py pd(): one aligned octet, DN3 = previous E3 ^ O0).  Everything else identical.

Gains (v4 README, votediff.json, tt): proportional +1290 / -950 ppm per active UP / DN leg for that ring cycle,
integral 3 ppm per net vote; 5 ring cycles vote latency; line +300 ppm, PRBS7, 4 bits per ring cycle; 0.04 UI rms
sampling jitter per sample.  Start residual = ring vs line/4 at vote-on (the FLL hand-over), swept.
Pass = |end frequency error| < 300 ppm and < 1 % of bits taken on the wrong side of an edge in the last half.
"""
import json
from pathlib import Path
import numpy as np

H = Path(__file__).resolve().parent


def prbs7(n):
    s, out = [1, 0, 1, 1, 0, 1, 0], []
    for _ in range(n):
        b = s[6] ^ s[5]; s = [b] + s[:6]; out.append(b)
    return np.array(out)


def sim(res_ppm, pairing, ncyc=4000, line_ppm=300, kup=1290, kdn=950, kint=3.0, lat=5, jit=0.04, seed=3,
        swap=False, open_=False):
    rng = np.random.default_rng(seed)
    bits = np.tile(prbs7(127), (4 * ncyc + 400) // 127 + 2)
    phi = 0.0            # data-sample position in UI relative to the bit centre (+ = late)
    integ = 0.0          # ppm from the integral path
    hist = []            # per-cycle samples (d0 e0 .. d3 e3)
    q = [(0, 0)] * lat   # queued (nup, ndn) per cycle
    fr, wrong = [], []
    n0 = 0               # index of first bit of this ring cycle
    for m in range(ncyc):
        s = np.zeros(8, int)
        bad = 0
        for k in range(4):
            n = n0 + k
            p = phi + rng.normal(0, jit)
            # data sample at centre+p: wrong bit if |p| > 0.5
            s[2 * k] = bits[n + int(np.floor(p + 0.5))]
            bad += abs(p) > 0.5
            pe = phi + 0.5 + rng.normal(0, jit)          # edge sample, between bit n and n+1
            s[2 * k + 1] = bits[n + int(np.floor(pe + 0.5))]
        hist.append(s)
        wrong.append(bad)
        if len(hist) >= 3:
            c, p1, p2 = hist[-1], hist[-2], hist[-3]
            up = [c[0] ^ c[1], c[2] ^ c[3], c[4] ^ c[5], c[6] ^ c[7]]
            if pairing == 'v4':
                # v4 bench: legs 2/3 come from the previous cycle relative to legs 0/1 (probe.json, d2[m-2] vs e1[m-1])
                up = [c[0] ^ c[1], c[2] ^ c[3], p1[4] ^ p1[5], p1[6] ^ p1[7]]
                dn = [c[1] ^ c[2], c[3] ^ p1[4], p1[5] ^ p1[6], p2[7] ^ c[0]]
            else:
                dn = [c[1] ^ c[2], c[3] ^ c[4], c[5] ^ c[6], p1[7] ^ c[0]]
            nu, nd = sum(up), sum(dn)
        else:
            nu = nd = 0
        if swap:
            nu, nd = nd, nu
        if open_:
            nu = nd = 0
        q.append((nu, nd))
        vu, vd = q.pop(0)
        integ += kint * (vu - vd)
        f_ppm = res_ppm + line_ppm + integ + kup * vu - kdn * vd     # ring vs nominal line/4 (ppm)
        rel = (1 + f_ppm * 1e-6) / (1 + line_ppm * 1e-6) - 1             # ring vs this line
        fr.append(rel * 1e6)
        phi -= 4 * rel           # ring fast -> samples drift early
        while phi < -0.5:        # slipped a bit: re-reference to the neighbouring bit
            phi += 1; n0 -= 1
        while phi > 0.5:
            phi -= 1; n0 += 1
        n0 += 4
    h = ncyc // 2
    end = float(np.mean(fr[h:]))
    wr = float(np.sum(wrong[h:]) / (4 * (ncyc - h)))
    return dict(res_ppm=res_ppm, pairing=pairing, swap=swap, open=open_, end_err_ppm=round(end, 1),
                wrong_side_frac=round(wr, 4), passed=bool(abs(end) < 300 and wr < 0.01))


if __name__ == '__main__':
    out = []
    for pairing in ('v4', 'silicon'):
        for res in (-3000, -2000, -1000, -500, 0, 300, 1000, 2000, 2500, 4000):
            out.append(sim(res, pairing))
    out.append(sim(1000, 'silicon', swap=True))     # negative control: loop sign broken
    out.append(sim(1000, 'silicon', open_=True))    # negative control: votes off
    for r in out:
        print(r)
    (H / 'loop_model.json').write_text(json.dumps(out, indent=1))
