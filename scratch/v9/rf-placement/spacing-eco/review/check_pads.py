"""Reconcile RF pad extraction, geometry deltas, smoke and board ties."""
from check_main import here,hashes
import hashlib,json,re
from pathlib import Path

root=here/'killers/pads'
project=here.parents[4]/'projects/programmable_transceiver_platform'
def read(name):
    return json.loads((root/name).read_text())

def ties(notes,report):
    actual={'VDD':set(),'VSS':set()}
    for net,which in re.findall(r':(VSS|VDD)->contact \[(\d+)\]',report['notes'][0]):
        assert int(which) not in actual[net]
        actual[net].add(int(which))
    assert len(actual['VDD'])==4 and len(actual['VSS'])==7
    assert not actual['VDD'].intersection(actual['VSS'])
    for net,expected in actual.items():
        label,=re.findall(r'`'+net+r'` contacts `([0-9, ]+)`',notes)
        assert sorted(expected)==sorted(map(int,label.split(',')))

def validate():
    assert (root/'preflight.exit').read_text().strip()=='0'
    sources={Path(p).name:h for h,p in map(str.split,(root/'input.sha256').read_text().splitlines())}
    for name in ('k3_run.sh','k3_padext.sh','k3_padring.py','k6_run.sh','k6_shuttle.py'):
        assert hashlib.sha256((project/'integration/killers'/name).read_bytes()).hexdigest()==sources[name]
    release={p:h for h,p in map(str.split,(here/'release/inputs.sha256').read_text().splitlines())}
    layers=read('layers.json')
    assert layers['raw']['sha256']==hashes['chip/pt_chip_top.gds']==sources['pt_chip_top.gds']
    assert layers['filled']['sha256']==release['rf/analog_filled.gds']==sources['analog_filled.gds']
    assert hashlib.sha256((root/'summary.json').read_bytes()).hexdigest()==sources['summary.json']
    smoke=read('summary.json')
    assert smoke['pass'] and smoke['selftest'] and smoke['mode']=='layout' and smoke['gds_sha256']==sources['pt_chip_top.gds']
    base=None
    for tag in ('raw','filled'):
        k=read('k6-'+tag+'.json')
        assert k['result']=='PASS' and k['chip']=='rf'
        assert set(k['neg'])=={'rename_top','move_origin','via5','pad_opening_removed','other_macro','foreign_block'}
        assert all(k['neg'].values())
        tests=k['checks']
        assert len(tests)==8 and all(t['ok'] for t in tests.values())
        assert tests['E_padmask']==dict(ok=True,mask_polys=75,missing_um2=0,missing_at=[])
        assert tests['C_layers'].pop('layers_used')==len(layers[tag]['counts'])
        if base is None:base=tests
        assert tests==base
    a,b=[layers[k]['counts'] for k in ('raw','filled')]
    fill=json.loads((here/'release/real.json').read_text())['dummies']
    expected={str(k)+'/4':fill[n] for k,n in zip((22,30,34,36,42,46,81),('COMP','Poly2','Metal1','Metal2','Metal3','Metal4','Metal5'),strict=True)}
    assert b.keys()-a.keys()==expected.keys() and not a.keys()-b.keys()
    expected.update({'111/5':724,'151/5':5,'152/5':64})
    assert {k:v-a.get(k,0) for k,v in b.items() if v!=a.get(k,0)}==expected
    k=read('k3.json')
    assert not k['fails'] and k['pad_instances_bound']==70 and k['pad_pins_checked']==557
    assert all(k[x]==74 for x in ('openings','sites_type_checked','sites_bond_map','wedge_openings_filled','wedge_openings_unfilled'))
    assert set(k['negative_controls'])=={'label_swap','bond_map_swap','opening_shape','oxide_03v3_on_pad'}
    assert all(k['negative_controls'].values()) and k['neg_oxide_findings']
    assert [name for name,d in k['pad_masters'].items() if d.get('oxide_findings')]==['neg_oxide']
    notes=(project/'integration/release/notes-rf.md').read_text()
    ties(notes,k)
    try:ties(notes.replace('22, 47, 50, 55','22, 47, 50, 56'),k)
    except AssertionError:pass
    else:raise AssertionError('Crossed contact accepted')
    print('74 sites, 557 pad pins, 11 board ties, seven added dummy layers verified')

if __name__=='__main__':
    validate()
