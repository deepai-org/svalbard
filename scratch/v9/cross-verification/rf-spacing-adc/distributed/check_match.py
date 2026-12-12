"""Recompute DC path targets and independently sum each corrected deck."""
import gzip,hashlib,json,subprocess,sys,tempfile
from pathlib import Path
from match_paths import scale

if not __debug__:
    raise RuntimeError('Assertions required')
here=Path(__file__).resolve().parent
eco=here.parents[2]/'rf-placement/spacing-eco'
targets=json.loads((here/'width-targets.json').read_text())
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    (root/'route').mkdir()
    (root/'route/routed.def').write_bytes(gzip.decompress((eco/'review/terminals/routed.def.gz').read_bytes()))
    (root/'strict.json').symlink_to(eco/'strict.json')
    (root/'lef').symlink_to(here/'lef')
    actual=json.loads(subprocess.check_output([sys.executable,here/'width_targets.py',root]))
    assert actual==targets

def audit(text):
    graph={}
    for line in text.splitlines():
        if not line.startswith('Rw'):continue
        _,a,b,r=line.split()
        assert float(r)>0
        for u,v in ((a,b),(b,a)):
            graph.setdefault(u,[]).append((v,float(r)))
    seen=set()
    for net,want in targets.items():
        key=net[3:].lower()
        a,b,c='lo'+key,'rx_'+key,'tx_'+key
        for start in (a,b):
            paths={start:0}
            stack=[start]
            while stack:
                n=stack.pop()
                for m,r in graph[n]:
                    if m not in paths:
                        paths[m]=paths[n]+r
                        stack.append(m)
            assert sum(len(graph[n]) for n in paths)==2*(len(paths)-1)
            if start==a:
                assert not seen.intersection(paths)
                seen.update(paths)
                assert abs(paths[b]-want['rx'])<1e-7 and abs(paths[c]-want['tx'])<1e-7
            else:
                assert abs(paths[c]-want['across'])<.001
    assert seen==graph.keys()

for corner in ('min','max'):
    original=(here/corner/'contact.spice').read_text()
    matched=scale(original,targets)
    assert hashlib.sha256(matched.encode()).hexdigest()==(here/f'matched-{corner}.sha256').read_text().strip()
    def rest(deck):
        return [row for row in deck.splitlines() if not row.startswith('Rw')]
    assert rest(original)==rest(matched)
    audit(matched)
    try:audit(original)
    except AssertionError:pass
    else:raise AssertionError('Default wire values passed the DC path test')
    print(corner,'12 pair distances matched, unchanged capacitances, default resistance rejected')
