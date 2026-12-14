"""Recount unfilled RF DRC and apply the project LVS gate to the archived findings."""
import gzip,hashlib,json,subprocess,sys,tempfile
from pathlib import Path
if not __debug__:raise RuntimeError('assertions required')
here=Path(__file__).resolve().parent
integration=here.parents[2]/'projects/programmable_transceiver_platform/integration'
d=here/'vf-checks'
def read(s):return json.loads((d/s).read_text())
swap=read('swap.json')
assert swap['identity'] is False and swap['candidate']==read('../../peer/macro/result.json')['gds']['new']
assert swap['staged']=='ba5b247c7e6613276f99cf8247be90df720c7e3837abb1c7bbc2ef2a05513cfc'
assert (d/'main/docker.exit').read_text().strip()=='0'
for name,rules in [('antenna','antenna'),('main','all,-antenna,-density,-cup')]:
    sub=d/name
    m=dict(pair.split('=',1) for pair in (sub/'meta.txt').read_text().split())
    assert m['sha256']==swap['staged'] and m['exit']=='0' and m['deck']=='live' and m['decks']==rules
    assert 'DRC RESULT: SUCCESS (0 violations)' in gzip.decompress((sub/'run.log.gz').read_bytes()).decode()
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'report.lyrdb'
        p.write_bytes(gzip.decompress((sub/'report.lyrdb.gz').read_bytes()))
        result=json.loads(subprocess.check_output([sys.executable,'-I',integration/'signoff/drc/count_lyrdb.py',p]))
        assert result==read(name+'/counts.json')==dict(total=0,rules={})
    print(name,'0 violations')
def stable(s):return {k:v for k,v in read(s).items() if k not in ('extract_s','total_s')}
assert stable('v9-lvs.json')==stable('lvs/chip/lvs.json')
assert read('check_conn.json')['pass_'] and not any(read('check_conn.json')['counts'].values())
assert read('device_check.json')['fail']==[] and read('wellmerge.json')['findings']==[]
subprocess.run([sys.executable,'-I',integration/'assembly/lvs_short_gate.py',d,'rf'],check=True)
if len(sys.argv)>1:
    run=Path(sys.argv[1])
    with (run/'chip/pt_chip_top.gds').open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==swap['staged']
    for p in ['lvs/chip/lvs.json','device_check.json','wellmerge.json','check_conn.json']:
        assert read(p)==json.loads((run/p).read_text())
    print('staged stream and reports match')
