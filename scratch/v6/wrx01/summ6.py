"""Collect runs/*/result.json (C6/C6b/G6/N6) into wrx01-v6.json and print a markdown table."""
import json, glob
from pathlib import Path
H = Path(__file__).resolve().parent
KEYS = ('case', 'pass', 'bit_errors', 'bits_checked', 'aim_res_ppm', 'f_prevote_err_ppm', 'f_end_err_ppm', 'sample_phase_mean_ui',
        'sample_phase_pkpk_ui', 'up_activity', 'dn_activity', 'vctrl_end', 'holdp_min_after', 'vstart', 'runtime_s', 'neg', 'error')
rows = []
for f in sorted(glob.glob(str(H / 'runs' / '*' / 'result.json'))):
    r = json.loads(Path(f).read_text())
    if not r.get('case', '').startswith(('C6', 'G6', 'N6', 'G7', 'N7')):
        continue
    rows.append({k: r.get(k) for k in KEYS} | dict(sha256=r.get('sha256'), pdfix=r.get('pdfix'), samp=r.get('samp'), ring=r.get('ring'),
                                                  corner=r.get('corner'), rail_v=r.get('rail_v'), vreg_v=r.get('vreg_v'), line_rate_bps=r.get('line_rate_bps')))
(H / 'wrx01-v6.json').write_text(json.dumps(rows, indent=1, default=float))
fmt = lambda x, n=0: '-' if x is None else (f'{x:.{n}f}' if isinstance(x, float) else str(x))
print('| case | pass | errors / bits | residual at vote-on (ppm) | end f err (ppm) | phase mean / pk-pk (UI) | UP / DN | runtime s |')
print('|---|---|---|---|---|---|---|---|')
for r in rows:
    print(f"| {r['case']} | {'PASS' if r['pass'] else 'fail'} | {r['bit_errors']} / {r['bits_checked']} | {fmt(r['f_prevote_err_ppm'])} | "
          f"{fmt(r['f_end_err_ppm'])} | {fmt(r['sample_phase_mean_ui'], 2)} / {fmt(r['sample_phase_pkpk_ui'], 2)} | "
          f"{fmt(r['up_activity'], 2)} / {fmt(r['dn_activity'], 2)} | {r['runtime_s']} |")
