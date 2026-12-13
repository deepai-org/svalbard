"""Record internal RF ring outputs during the actual board sequence."""
import hashlib,json,sys
from pathlib import Path
here=Path(__file__).resolve().parent
startup=here.parents[1]/'v10/rf-startup'
sys.path.insert(0,str(startup))
import sparse

def build(dest,corner):
    sparse.build(dest,corner,'sparse')
    base=startup/'evidence'/('board-sparse-'+corner)
    deck=dest/'tb.cir'
    src=deck.read_text()
    assert deck.read_bytes()==(base/'tb.cir').read_bytes()
    f=dest/'inputs.json'
    assert f.read_bytes()==(base/'inputs.json').read_bytes()
    meta=json.loads(f.read_text())
    names=[f'xpll.xring.o{i}.t0' for i in range(8)]
    meta['columns']+=names
    meta['stop_ns']=55
    start=meta['enable_ns']
    orig=f'tran 500n {start+320}n 0 2u'
    assert src.count(orig)==1
    src=src.replace(orig,f'tran 500n {start+55}n 0 2u')
    extra=''.join(f' v({name})' for name in names)
    deck.write_text(''.join(s.rstrip() + extra+'\n' if s.startswith(('.save ','wrdata ')) else s for s in src.splitlines(True)))
    assert deck.read_text().count(extra)==2
    for item in (deck,Path(__file__)):
        meta['hashes'][item.name]=hashlib.sha256(item.read_bytes()).hexdigest()
    f.write_text(json.dumps(meta,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]).resolve(),sys.argv[2])
