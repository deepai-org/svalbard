"""Vote injection = step run minus its idle twin (same deck, no votes): removes the ring-filter settling after release.
Windows (ns after thold): UP 25-35, DN 65-75.  Reports the proportional frequency step during each window (all forced legs)
and the integral residue (VCTRL and frequency 25 ns after each window)."""
import sys, json, numpy as np, cl4, sims
from pathlib import Path
def ld(n):
    d = np.loadtxt(cl4.H / 'runs' / n / 'tran.txt'); return d
def per(d, a, b, vt):
    ph = sims.crossings(d[:, 0], d[:, 1], vt); return cl4.fit(ph, a, b)
out = {}
for s, i in [a.split(':') for a in sys.argv[1:]]:
    k = cl4.CASES[s]; th = k['thold']; vreg = cl4.CORNERS[k['c']][3]
    S, I = ld(s), ld(i)
    w = lambda a, b: (per(S, th + a, th + b, vreg / 2), per(I, th + a, th + b, vreg / 2))
    v = lambda t: (float(np.interp(th + t, S[:, 0], S[:, 2])), float(np.interp(th + t, I[:, 0], I[:, 2])))
    nleg = len(k.get('legs', (0, 1, 2, 3))); f0 = 2.5e9 / 4
    nv = nleg * 10e-9 * f0
    up, dn = w(26e-9, 35e-9), w(66e-9, 75e-9)
    aup, adn = w(45e-9, 64e-9), w(85e-9, 100e-9)
    r = dict(step=s, idle=i, corner=k['c'], legs=nleg, votes_per_window=nv,
             prop_up_ppm=(up[0] / up[1] - 1) * 1e6, prop_dn_ppm=(dn[0] / dn[1] - 1) * 1e6,
             int_up_ppm=(aup[0] / aup[1] - 1) * 1e6, int_dn_ppm=(adn[0] / adn[1] - 1) * 1e6,
             dvctrl_up_mV=(v(60e-9)[0] - v(60e-9)[1]) * 1e3, dvctrl_dn_mV=((v(100e-9)[0] - v(100e-9)[1]) - (v(60e-9)[0] - v(60e-9)[1])) * 1e3)
    r['prop_ppm_per_leg_up'] = r['prop_up_ppm'] / nleg; r['prop_ppm_per_leg_dn'] = r['prop_dn_ppm'] / nleg
    r['int_ppm_per_vote_up'] = r['int_up_ppm'] / nv; r['int_ppm_per_vote_dn'] = r['int_dn_ppm'] / nv
    r['prop_updn_ratio'] = abs(r['prop_up_ppm'] / r['prop_dn_ppm']) if r['prop_dn_ppm'] else None
    out[s] = r; print(json.dumps({a: (round(b, 3) if isinstance(b, float) else b) for a, b in r.items()}))
p = cl4.H / 'votediff.json'; old = json.loads(p.read_text()) if p.exists() else {}; old.update(out); p.write_text(json.dumps(old, indent=1))
