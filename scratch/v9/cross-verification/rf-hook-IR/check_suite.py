"""Check both physical fault seeds and all five K2 results against the complete rerun."""
from pathlib import Path
import json,hashlib,subprocess,sys
def read(name):return json.loads((Path('results')/('k2_rf_'+name+'.json')).read_text())
rows=Path('k2-ok.sha256').read_text().splitlines()
seen=set()
for line in rows:
    h,p=line.split()
    if not p.endswith('.json'):continue
    name=Path(p).name
    assert hashlib.sha256((Path('results')/name).read_bytes()).hexdigest()==h
    seen.add(name)
assert seen=={'heavy_rf.json'}|{f'k2_rf_{s}.json' for s in ['real','break','short','ir','onecut']}
a,b,c=map(read,['real','break','short'])
assert a['result']=='PASS' and not a['fails'] and len(a['warn'])==173
assert b['result']==c['result']=='FAIL' and b['neg']=='break' and c['neg']=='short'
assert b['seed']['net']=='VDD__HK0' and len(b['fails'])==2
assert all(s.startswith('CONT ') for s in b['fails']) and any('por.vdd3v3' in s for s in b['fails'])
assert c['seed']['rail']=='RAIL_pll' and c['seed']['vdd_pin']==['por','vdd3v3']
assert any(s.startswith('SHORT ') and 'RAIL_pll' in s and 'VDD' in s for s in c['fails'])
audit=subprocess.check_output([sys.executable,'audit_cache.py','results','negative'])
assert json.loads(audit)==json.loads(Path('audit-results.json').read_text())
print('Five K2 reports verified with break, short and single-cut controls')
