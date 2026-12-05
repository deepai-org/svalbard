import sys, json, cl4
from pathlib import Path
for n in sys.argv[1:]:
    k = cl4.CASES[n]; w = cl4.H / 'runs' / n
    old = json.loads((w / 'result.json').read_text())
    k['vstart'] = old.get('vstart')
    t1 = k['thold']; meta = dict(windows=(t1 + 25e-9, t1 + 35e-9, t1 + 65e-9, t1 + 75e-9)) if k['step'] else dict(ui=1 / old['line_rate_bps'])
    r = cl4.analyse(n, k, meta, w)
    for x in ('runtime_s', 'sha256', 'ring', 'nb', 'samp', 'klu', 'tmax', 'uic'): r[x] = old.get(x)
    (w / 'result.json').write_text(json.dumps(r, indent=1, default=float)); print(json.dumps({a: r.get(a) for a in ('case','pass','prop_up_ppm','prop_dn_ppm','int_up_ppm','int_dn_ppm','int_ppm_per_vote_up','int_ppm_per_vote_dn','updn_asym','dvctrl_up_mV','dvctrl_dn_mV')}, default=float))
