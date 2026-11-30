#!/usr/bin/env python3
"""RFT-07 option (a) scoping: cascode vs no cascode (schematic, all blocks schematic), board-matched saturated chain at tt and
ss/32 C/3.50 V. Reports the fundamental and the peak pad voltage (pad_p): without the cascode it is the 3.3 V output pair's drain."""
import json, os
import numpy as np
from pathlib import Path
import simulate as S
HERE = Path(__file__).resolve().parent
res = {}
for tag in ('cas', 'nocas'):
    os.environ['RFTX_VIEWFILES'] = json.dumps({'rfdriver': f'generated/cand/sch_{tag}.spice'})
    zw = S.run_decks({'zout': S.zout_deck('sch', out='zout.txt')}, f'cas_z_{tag}'); zd = np.loadtxt(zw / 'zout.txt')
    m = S.design_match(complex(zd[1], zd[3]))
    cs = {'tt': dict(), 'ss350': dict(corner='ss', temp=32, vdd=3.50), 'ff335': dict(corner='ff', temp=22, vdd=3.35)}
    decks = {f'{tag}_{c}': S.chain_deck('sch', match=m, vin_i=1.0, sat=1, out=f'{tag}_{c}.txt', **kw) for c, kw in cs.items()}
    w = S.run_decks(decks, f'cas_{tag}')
    for n in decks:
        t, y = S.load(w, n); t1 = 8e-9; t0 = t1 - 8 / S.F_LO; mm = t >= t0
        f1 = S.tone(t, y[:, 0], S.F_LO, t0, t1)
        res[n] = dict(fund_dBm=round(S.dbm(f1), 2), pad_p_peak_V=round(float(y[mm, 13].max()), 3), pad_p_min_V=round(float(y[mm, 13].min()), 3))
        print(n, res[n])
json.dump(res, open(HERE / 'generated/rf_tx-cas-study.json', 'w'), indent=1)
