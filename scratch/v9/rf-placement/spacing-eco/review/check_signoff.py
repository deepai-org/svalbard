"""Review the unfilled RF signoff run independently of the shuttle gate."""
from check_main import here,hashes
import json
import sys
from pathlib import Path

root=here/'raw-signoff'
raw=(root/'signoff.json').read_bytes()
if len(sys.argv)>1:
    assert len(sys.argv)==2 and raw==Path(sys.argv[1]).read_bytes()
s=json.loads(raw)
assert s['head']=='9bc1da8b41eeabbe3e4906f67e2414e3b288bb8c'
assert s['gds_sha256']==hashes['chip/pt_chip_top.gds']
assert s['chip']=='pt_rf' and s['all'] and s['pass_'] and not s['collect_only']
names='check_top drt macro_supply check_conn lvs_name padsup cup shortcheck grid_conn chip_smoke density density_filled antenna drc_main lvs_bb'.split()
assert [row['check'] for row in s['checks']]==names
rows=dict(zip(names,s['checks'],strict=True))
for name,row in rows.items():
    assert row['status']==('info' if name=='density' else 'pass')
    assert all(v is True for v in row['gates'].values())
assert sum(len(r['gates']) for r in rows.values())==39
for name in ('drc_main','antenna','density_filled'):
    assert rows[name]['info']['total']==0
assert rows['density_filled']['info']['negative control']=={'DCF.1a':3}
import hashlib
import re
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
assert digest(root/'pads.json')=='b2debe6d3139aafe2e3dcd5373c596a9d9484733b124a71f1f8a670f60daed4b'
script=here.parents[4]/'projects/programmable_transceiver_platform/integration/signoff/signoff_selftest.py'
assert digest(script)=='176fedeec5c8e6c3cbe4138a205582f0942967ffc39a6ebe6fe529686b46fd57'
old=(root/'before.log').read_text().splitlines()
assert old[0].split()==['FAIL','clean','rc','1',"{'grid_conn':","'fail'}"]
new=(root/'after.log').read_text().splitlines()
assert new[-2:]==['COVERAGE PASS','SIGNOFF SELFTEST PASS']
assert len(new)==len(old)+1
assert [x for x in new[1:-2] if 'grid missing pad boxes' not in x]==old[1:-2]
assert new[0].split()==['PASS','clean','rc','0']
assert all(re.fullmatch(r'PASS .+ rc 1 *',line) for line in new[1:-2])
for name in ('clean','missing'):
    report=json.loads((root/(name+'.json')).read_text())
    assert report['gds_sha256']==s['gds_sha256'] and report['collect_only']
    assert report['pass_']==(name=='clean')
    failed=[row['check'] for row in report['checks'] if row['status'] not in ('pass','info')]
    assert failed==([] if name=='clean' else ['grid_conn'])
    grid,=[r for r in report['checks'] if r['check']=='grid_conn']
    if name=='clean':
        assert grid['gates']==rows['grid_conn']['gates']
    else:
        assert grid['gates']['every block fed'] is False
        assert grid['info']['unfed']==2 and rows['grid_conn']['info']['unfed']==0
print('RF raw signoff',s['gds_sha256'][:8],'39 gates and',len(new)-3,'faults checked')
