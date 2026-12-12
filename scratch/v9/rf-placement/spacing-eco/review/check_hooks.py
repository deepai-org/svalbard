"""Verify all routed supply hook endpoints outside the 813 fixed nets."""
import copy
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

if not __debug__:
    raise RuntimeError('Assertions required')
root=Path(__file__).resolve().parent
data=root/'terminals'
extra=data/'extra-hooks'
def load(name):
    return json.loads((data/name).read_bytes())

def read(name):
    return gzip.decompress((data/name).read_bytes())

def inputs():
    hashes={name:h for h,name in map(str.split,(extra/'inputs.sha256').read_text().splitlines())}
    stream=(root/'release/filled-lo-input.sha256').read_text().split()[0]
    assert hashes.pop('release-stream/fill/analog_filled.gds')==stream
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        for name,h in hashes.items():
            if name.startswith('lef/'):
                blob=read(name+'.gz')
            elif name=='route/routed.def':
                blob=read('routed.def.gz')
            elif name=='extra-hooks/extract.py':
                blob=(data/'extract.py').read_bytes()
            else:
                blob=(data/name).read_bytes()
            assert hashlib.sha256(blob).hexdigest()==h,name
            out=base/name
            out.parent.mkdir(exist_ok=True)
            out.write_bytes(blob)
        (base/'probe-pins.json').write_bytes(read('probe-pins.json.gz'))
        regenerated=subprocess.check_output([sys.executable,'extra-hooks/targets.py'],cwd=base)
        assert regenerated==(extra/'probe-pins.json').read_bytes()
    return json.loads(regenerated)

def verify(rows,targets):
    assert rows.keys()==targets.keys()
    rails={}
    for name,pins in targets.items():
        row=rows[name]
        rail=name.split('__')[0]
        assert row['connected'] and len(row['common'])==1
        node=row['common'][0]
        assert node[0]=='pt_chip_top' and rails.setdefault(rail,node)==node
        assert row['pins'].keys()==pins.keys() and len(pins)==2
        assert all(hits==[node] for hits in row['pins'].values())
    assert rails['VDD']!=rails['VSS']

if __name__=='__main__':
    targets=inputs()
    rows=load('extra-hooks/result.json')
    verify(rows,targets)
    fixed=json.loads(read('release.json.gz'))
    reference=load('supply-review.json')['results']['filled']
    assert set(reference['raw_smoke_only'])==rows.keys()-fixed.keys()
    assert reference['terminal_groups']==367
    for witness in ['VDD__HK51','VSS__HK248']:
        assert rows[witness]==fixed[witness]
    for name in ('VDD__HK50','VDD__HK54','VSS__HK249'):
        bad=copy.deepcopy(rows)
        ref='VDD__HK51' if name.startswith('VSS') else 'VSS__HK248'
        pin=next(p for p in targets[name] if not p.startswith('pdn.'))
        bad[name]['pins'][pin]=rows[ref]['common']
        try:
            verify(bad,targets)
        except AssertionError:
            continue
        raise ValueError('crossed pin accepted '+pin)
    print('All three routed hooks match both rail witnesses. Three crossed-pin controls rejected.')
