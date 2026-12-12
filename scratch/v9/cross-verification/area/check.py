"""Reconcile raw-layer area counts with the precheck 1.8.3 layer map."""
from collections import Counter
import gzip,hashlib,json,sys
from pathlib import Path
import xml.etree.ElementTree as ET

if not __debug__:
    raise RuntimeError('Assertions required')
here=Path(__file__).resolve().parent
def read(name):
    return json.loads((here/name).read_text())

def normalized(counts):
    result=Counter(counts)
    mapping=read('map.json')['mapping']
    assert mapping=={f'{n}/4':f'{n}/0' for n in (30,34,36,42,46,81)}
    for source,target in mapping.items():
        assert result[source]>0
        result[target]+=result.pop(source)
    return dict(result)

def verify():
    docs={k:read(k+'.json') for k in ('rf','wired','read','id')}
    assert docs['wired']['sha256']==read('../wired-stage-precheck-inputs.json')['release']
    reference=read('../../rf-placement/spacing-eco/review/killers/pads/layers.json')['filled']
    assert docs['rf']['sha256']==reference['sha256'] and docs['rf']['layers']==reference['counts']
    for tag,d in docs.items():
        assert not d['findings'] and d['top']=='pt_chip_top'
        assert sorted(d['seeds'])==sorted([[f'{n}/4','wire','(0,0;0,100)'] for n in (22,30,34,36,42,46,81)])
        assert all(v>0 for v in d['layers'].values())
        print(tag,d['sha256'][:8],len(d['layers']),'layers',sum(d['layers'].values()),'nontext shapes')
    mapped=normalized(docs['rf']['layers'])
    assert mapped==docs['read']['layers']
    for layer in (34,36,42,46,81):
        mapped[f'{layer}/0']+=8
    assert mapped==docs['id']['layers']
    for tag in ('rf','wired'):
        root=ET.parse(here/(tag+'.lyrdb'))
        assert root.findtext('top-cell')=='pt_chip_top' and len(root.find('items'))==0 and not root.findall('.//item')
        names=[x.text for x in root.findall('./categories/category/name')]
        expected=set(normalized(docs[tag]['layers']))|{'30/10','58/0','63/63'}
        assert sorted(names)==sorted(x+'_zero_area' for x in expected)
        print(tag,len(names),'zero-area categories, no markers')
    for path in map(Path,sys.argv[1:]):
        name=path.parent.name.removeprefix('pt_')
        assert name in ('wired','rf')
        with (path/'pt_chip_top.gds').open('rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==docs[name]['sha256']
        db,=path.glob('09-*.lyrdb.gz')
        assert gzip.decompress(db.read_bytes())==(here/(name+'.lyrdb')).read_bytes()
        print(name,'bundle GDS and zero-area XML match')

if __name__=='__main__':
    verify()
