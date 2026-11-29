#!/usr/bin/env python3
"""rfdriver start-up time from a 0 V supply ramp (10 ns), reference clamped and ramped, enables at 15 ns: rfdriver current vs
time over 5 us (LO held static: bias start-up only). Reports the time to 90 % of the DC-start current."""
import json, os, re
import numpy as np
import simulate as S
import start_diag as SD
os.environ['RFTX_VIEWFILES'] = json.dumps({'rfdriver': 'generated/cand/sch_cas.spice'})
decks = {}
for lab, kw in {'ss350': dict(corner='ss', temp=32, vdd=3.50), 'tt330': dict(vdd=3.30)}.items():
    d = S.chain_deck('sch', match=SD.m, vin_i=0.0, out=f'{lab}_t.txt', **kw)
    d = re.sub(r'^(Vlo[iq][pn] \S+ 0) PULSE\([^)]*\)', r'\1 0', d, flags=re.M)       # LO static
    d = SD.ramp(SD.clamp(d), kw['vdd'], '10n', en_delay='15n').replace('tran 5p 400n 0 5p uic', 'tran 0.2n 5u 0 0.2n uic')
    decks[f'{lab}_t'] = d
w = S.run_decks(decks, 'start_time')
res = {}
for n in decks:
    t, y = S.load(w, n); i = -y[:, 6]; fin = float(np.mean(i[t > 4.5e-6]))
    t90 = float(t[np.argmax(i >= 0.9 * fin)]) if fin > 0 else None
    res[n] = dict(final_mA=round(1e3 * fin, 2), t90_us=round(t90 * 1e6, 3) if t90 else None,
                  at_400ns_mA=round(1e3 * float(np.interp(400e-9, t, i)), 2), at_1us_mA=round(1e3 * float(np.interp(1e-6, t, i)), 2))
    print(n, res[n])
json.dump(res, open('generated/rf_tx-start-time.json', 'w'), indent=1)
