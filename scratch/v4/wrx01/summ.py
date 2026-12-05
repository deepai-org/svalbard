"""Collect runs/*/result.json (+ fmap) into wrx01-v4sim.json and print a table."""
import json
from pathlib import Path
H = Path(__file__).resolve().parent
res = {}
for f in sorted((H / 'runs').glob('*/result.json')):
    res[f.parent.name] = json.loads(f.read_text())
keys_loop = ('pass', 'ring', 'corner', 'rail_v', 'vreg_v', 'rate', 'line_rate_bps', 'res_ppm', 'ppm', 'kp', 'g', 'lat', 'vstart',
             'f_start_err_ppm', 'f_end_err_ppm', 'vctrl_end', 'vctrl_step_handover_mV', 'vctrl_span_after_settle_mV',
             'bits_checked', 'bit_errors', 'first_err_ns', 'sample_phase_mean_ui', 'sample_phase_pkpk_ui', 'sample_phase_rms_ui',
             'up_activity', 'dn_activity', 'holdp_min_after', 'runtime_s', 'neg', 'T', 'settle', 'error')
keys_step = ('pass', 'ring', 'corner', 'rail_v', 'legs', 'f_lock_hz', 'prop_up_ppm', 'prop_dn_ppm', 'int_up_ppm', 'int_dn_ppm',
             'int_ppm_per_vote_up', 'int_ppm_per_vote_dn', 'updn_asym', 'dvctrl_up_mV', 'dvctrl_dn_mV', 'votes_per_window',
             'holdp_after', 'runtime_s', 'error')
out = {'loops': {}, 'steps': {}}
for n, r in res.items():
    if r.get('step'):
        out['steps'][n] = {k: r.get(k) for k in keys_step}
    else:
        out['loops'][n] = {k: r.get(k) for k in keys_loop}
out['sha256'] = next(iter(res.values()), {}).get('sha256')
fm = {}
for d in ('fmap', 'fmap_rc'):
    for f in sorted((H / d).glob('*/result.json')):
        r = json.loads(f.read_text()); fm.setdefault(d, []).append(r)
out['fmap'] = fm
(H / 'wrx01-v4sim.json').write_text(json.dumps(out, indent=1, default=float))
fmt = lambda v, p=1: '-' if v is None else (f'{v:.{p}f}' if isinstance(v, float) else str(v))
print('case | ring | rail | rate Gb/s | start ppm | end ppm | errors/bits | phase pk-pk UI | VCTRL end | pass')
for n, r in out['loops'].items():
    print(' | '.join([n, str(r['ring']), fmt(r['rail_v'], 2), fmt((r['line_rate_bps'] or 0) / 1e9, 3), fmt(r['f_start_err_ppm'], 0),
                      fmt(r['f_end_err_ppm'], 0), f"{r['bit_errors']}/{r['bits_checked']}", fmt(r['sample_phase_pkpk_ui'], 3),
                      fmt(r['vctrl_end'], 3), str(r['pass']), str(r.get('error') or '')[:60]]))
print('step | ring | legs | prop up/dn ppm | int up/dn ppm | int ppm/vote up/dn | asym | pass')
for n, r in out['steps'].items():
    print(' | '.join([n, str(r['ring']), str(r['legs']), f"{fmt(r['prop_up_ppm'], 0)}/{fmt(r['prop_dn_ppm'], 0)}",
                      f"{fmt(r['int_up_ppm'], 0)}/{fmt(r['int_dn_ppm'], 0)}",
                      f"{fmt(r['int_ppm_per_vote_up'], 2)}/{fmt(r['int_ppm_per_vote_dn'], 2)}", fmt(r['updn_asym'], 2), str(r['pass']),
                      str(r.get('error') or '')[:60]]))
