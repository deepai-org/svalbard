#!/usr/bin/env python3
"""RFT-07 option (c), paper + simulation study only (no board change): sweep the board balun ratio (differential load the
driver sees) on the board-matched chain bench, all blocks R+C (interim i13), saturated constant envelope.
    python3 balun_sweep.py  -> generated/rf_tx-balun-sweep.json
Reports fundamental at the 50 ohm load (after the balun loss) and 2nd / 3rd harmonic at the load (dBc) per corner."""
import json, os
import numpy as np
from pathlib import Path
import simulate as S
HERE = Path(__file__).resolve().parent
os.environ['RFTX_VIEWFILES'] = json.dumps({'txmix_i': 'generated/cand/txmix_i.rc.spice', 'txmix_q': 'generated/cand/txmix_q.rc.spice',
                                           'txsum': 'generated/cand/txsum.rc.spice', 'rfdriver': 'generated/cand/iter_i13.rc.spice'})
zw = S.run_decks({'zout': S.zout_deck('ext', out='zout.txt')}, 'balun_zout'); zd = np.loadtxt(zw / 'zout.txt')
base = S.design_match(complex(zd[1], zd[3]))
corners = {'tt': dict(), 'ss350': dict(corner='ss', temp=32, vdd=3.50), 'ff335': dict(corner='ff', temp=22, vdd=3.35)}
decks = {}
for r in (50, 100, 150, 200, 300, 400):
    m = dict(base, balun_ratio_ohm=float(r))
    for c, kw in corners.items():
        decks[f'r{r}_{c}'] = S.chain_deck('ext', match=m, vin_i=1.0, sat=1, out=f'r{r}_{c}.txt', **kw)
w = S.run_decks(decks, 'balun_sweep')
res = {}
for n in decks:
    t, y = S.load(w, n); t1 = 8e-9; t0 = t1 - 8 / S.F_LO
    f1 = S.tone(t, y[:, 0], S.F_LO, t0, t1); h2 = S.tone(t, y[:, 0], 2 * S.F_LO, t0, t1); h3 = S.tone(t, y[:, 0], 3 * S.F_LO, t0, t1)
    res[n] = dict(fund_dBm=round(S.dbm(f1), 2), h2_dBc=round(20 * np.log10(max(h2, 1e-12) / f1), 1), h3_dBc=round(20 * np.log10(max(h3, 1e-12) / f1), 1))
    print(n, res[n])
json.dump(dict(base_match=base, results=res), open(HERE / 'generated/rf_tx-balun-sweep.json', 'w'), indent=1)
