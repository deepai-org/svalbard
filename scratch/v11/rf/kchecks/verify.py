"""Replay the v11 RF K-check report assertions and flat-ring body count."""
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

if not __debug__:
    raise RuntimeError('requires assertions')
root = Path(__file__).resolve().parent
def read(key):
    return json.loads((root / (key + '.json')).read_text())

for line in (root/'records.sha256').read_text().splitlines():
    digest, path = line.split('  ')
    assert hashlib.sha256((root/path).read_bytes()).hexdigest() == digest, path
for tag, nf, pf in [('old',368,414), ('new',371,415)]:
    with gzip.open(root/f'../../peer/macro/{tag}.spice.gz','rt') as f:
        bodies = Counter((p[5],p[4]) for p in map(str.split,f)
                         if len(p)>5 and p[5] in ('nfet_03v3','pfet_03v3'))
    assert bodies == {('nfet_03v3','VSS'):nf, ('pfet_03v3','VDD'):pf}
for key, count in [('binding/k1-',4),('binding/k9-',5),('k8-full/rf-',3)]:
    paths=list(root.glob(key+'*.json'))
    assert len(paths)==count
    for p in paths:
        d=json.loads(p.read_text())
        assert d['pass_'] == (p.stem==Path(key+'none').name),p
        if key=='binding/k1-':
            assert d['gds_sha256']=='ba5b247c7e6613276f99cf8247be90df720c7e3837abb1c7bbc2ef2a05513cfc'
a=read('binding/k1-none')['counts']
assert a['phys_bound_instances']==a['ref_instances']==263
assert a['provider_pad_pins_verified']==a['provider_pad_pins_expected']==468
for tag in ('real','ir','break','short','onecut'):
    d=read('supply/k2_rf_'+tag)
    assert d['result']==('PASS' if tag in ('real','ir') else 'FAIL')
    assert bool(d['fails']) == (tag not in ('real','ir'))
d=read('k3')
assert not d['fails'] and len(d['negative_controls'])==4 and all(d['negative_controls'].values())
p=read('pair/out/k4_raw')
e=read('pair/endpoints')
assert len(p['overall'])==4 and all(p['overall'].values())
assert len(e['waveforms'])==39 and set(e['waveforms'])==set(p['sim_status'])
assert all(v['ok'] and v['seconds']>0 for v in p['sim_status'].values())
for chip in ('wired','rf'):
    for key,value in p['provenance']['pt_'+chip]['hashes'].items():
        assert value['actual']==value['expected']==e[chip]['inputs'][key]
assert len(read('supply/k2_rf_ir')['rows'])==497
assert 'FAILS: none' in (root/'k4/preview-bootpath-full.txt').read_text()
d=read('k5')
assert d['neg_top']['caught'] and d['neg_block']['caught']
assert d['top']['bound']==263 and d['blocks']['mos']==806203
assert not any(d['top'][k] for k in 'FLOAT_INPUT UNBOUND SPLIT UNDRIVEN UNKNOWN PIN_OPEN'.split())
assert not any(d['blocks'][k] for k in ['errors','skipped','FLOAT'])
for t in ['filled','unfilled']:
    d=read('k6-'+t+'/k6-rf')
    assert d['result']=='PASS' and len(d['neg'])==6 and all(d['neg'].values())
risk=(root/'../../../../projects/programmable_transceiver_platform/spec/risk-register.md').read_text()
for key in 'INT-32 INT-33 INT-34 INT-36 INT-37 INT-38 PDN-12'.split():
    row,=[s for s in risk.splitlines() if s.startswith('| '+key+' |')]
    assert row.split('|')[6].strip()=='mitigated'
d=read('k8-full/rf-none')['counts']
assert d['spice_blocks_scanned']==53 and d['spice_mos_scanned']==43836-783+469
assert d['gds_nwell_active_total']==4461 and d['p0_findings']==0
d=read('k10/rf/real')
assert d['fail']==0 and sum(d['touch'].values())==0 and sum(d['dummies'].values())==738220
assert read('k10/rf/seeded')['fail']==3
d=read('k11/k11_backpower')
assert d['verdict']=='PASS' and not d['findings'] and len(d['neg'])==3
assert all(v['detected'] for v in d['neg'].values())
print('RF v11 K report checks passed')
