"""Compare pin partitions without relying on KLayout's transient net IDs."""
from collections import Counter,defaultdict
import gzip,hashlib,json
from pathlib import Path
from check_main import here,hashes
from check_floating import check,read
root=here/'killers/k5'
def raw(name):
    return json.loads(gzip.decompress((root/(name+'.json.gz')).read_bytes()))
def groups(data):
    ids=defaultdict(list)
    for c in data['subcircuits']:
        for pin,labels in c['pins'].items():
            if pin:
                for label in labels:
                    ids[label].append((c['cell'],c['trans'],pin))
    return Counter(tuple(sorted(row)) for row in ids.values())
def changed(base,other):
    assert base['gds_instances']==other['gds_instances']
    assert len(base['subcircuits'])==len(other['subcircuits'])==1907
    before,after=groups(base),groups(other)
    return list((before-after).elements()),list((after-before).elements())
def verify():
    result=check(*read(root))
    assert result==json.loads((root/'floating.json').read_text())
    assert result['second_extract']==['por','pt_lna']
    expected={p:h for h,p in map(str.split,(root/'inputs.sha256').read_text().splitlines())}
    assert expected['chip/pt_chip_top.gds']==hashes['chip/pt_chip_top.gds']
    entries=(root/'floating.sha256').read_text().splitlines()
    assert len(entries)==80
    for row in entries:
        h,name=row.split()
        p=here/name if name=='check_floating.py' else root/Path(*Path(name).parts[2:])
        assert hashlib.sha256(p.read_bytes()).hexdigest()==h
    return changed(raw('top_raw'),raw('top_raw_neg'))
enable=(('pt_aosc','r0 *1 2294.5,3054','EN'),('pt_digital_macro','r0 *1 1236,3304.4','c_aosc_en'))
if __name__=='__main__':
    lost,added=verify()
    assert enable in lost and (enable[1],) in added
    assert sorted(map(len,lost))==[2,2,2,2,4059]
    assert sorted(map(len,added))==[1]*8+[4058]
    assert {p[2] for g in lost if len(g)==2 for p in g}=={
        'EN','c_aosc_en','spi_miso','A','SEL','atb0_sw[28]','IBIAS','BIAS_pll_ring_rx'}
    print('K5 passed. Broad fault changed five named pin groups including c_aosc_en.')
