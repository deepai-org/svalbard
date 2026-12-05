"""Collect results/*.json into wtx08-v4sim.json + a markdown table (stdout)."""
import json, glob
from pathlib import Path
H = Path(__file__).resolve().parent
LIM = dict(eye_h_v=0.200, eye_w_ui=0.45, min_bits=200)          # s13/LIMITS.md real-chain limit (block)
rows = []
for f in sorted(glob.glob(str(H / 'results' / '*.json'))):
    d = json.load(open(f)); fr = d.get('far') or {}; pd = d.get('pad') or {}
    ok = bool(fr and fr.get('errors', 1) == 0 and fr.get('bits', 0) >= 200 and fr.get('eye_h_v', 0) >= .2 and fr.get('eye_w_ui', 0) >= .45)
    rows.append(dict(tag=d['tag'], corner=d.get('corner'), temp=d.get('temp'), vdd=d.get('vdd'), vring=d.get('vring'),
                     target_gbps=round(d.get('target_rate', 0) / 1e9, 4), meas_gbps=fr.get('rate_gbps'), ring=d.get('ring'), pad=d.get('padm'),
                     codes=d.get('codes'), net_sha256=d.get('net_sha256'), pad_sha256=d.get('pad_sha256'), t_run_ns=d.get('t_run_ns'), i_avg_ma=d.get('i_avg_ma'),
                     far=dict((k, fr.get(k)) for k in ('errors', 'bits', 'eye_h_v', 'eye_w_ui', 'eye_w_ps', 'dj_pp_ps', 'amp_pp_v', 'ui_ps')),
                     pad_pp_v=pd.get('amp_pp_v'), pad_eye_h_v=pd.get('eye_h_v'), verdict='PASS' if ok else 'FAIL', reason=d.get('reason')))
json.dump(dict(limits_block=LIM, rows=rows), open(H / 'rows.json', 'w'), indent=1)
print('| tag | corner/T/VDD | rate tgt->meas Gb/s | far eye V | width UI | DJ pp ps (UI) | far swing Vpp | pad swing Vpp | err/bits | verdict |')
print('|---|---|---|---|---|---|---|---|---|---|')
for r in rows:
    f = r['far']; dj = f.get('dj_pp_ps'); ui = f.get('ui_ps')
    print(f"| {r['tag']} | {r['corner']}/{r['temp']}/{r['vdd']} | {r['target_gbps']}->{r['meas_gbps']} | {f.get('eye_h_v')} | {f.get('eye_w_ui')} | "
          f"{dj} ({round(dj / ui, 3) if dj and ui else None}) | {f.get('amp_pp_v')} | {r['pad_pp_v']} | {f.get('errors')}/{f.get('bits')} | {r['verdict']} {r['reason'] or ''} |")
