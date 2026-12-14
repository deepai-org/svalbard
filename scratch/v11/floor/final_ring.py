"""Substitute the extracted v11 CDR macro in the RF board test."""
import gzip
from switched import build as trial,Path,json,sha,sys
def build(d,corner,variant,stop=640):
    if variant!='vf':return trial(d,corner,variant,stop)
    trial(d,corner,'base',stop)
    deck=d/'tb.cir'
    meta=d/'inputs.json'
    m=json.loads(meta.read_text())
    ring=d/'pt_pll_ring.rc.spice'
    src=Path(__file__).with_name('vf.rc.spice.gz')
    old=ring.read_bytes().splitlines()[2]
    ring.write_bytes(gzip.decompress(src.read_bytes()))
    assert sha(ring)=='fb6d1fbc82aa83f07d0f3ad6e83ff3a6ad2ab43cad9e58b1ccf1833a44ad268d'
    assert ring.read_bytes().splitlines()[2]==old
    extra=' v(xpll.a_9000_79468#) v(xpll.a_12912_77156#) v(xpll.xhf.enb.t11)'
    text='\n'.join(line+extra if line.startswith(('.save ','wrdata ')) else line for line in deck.read_text().splitlines())+'\n'
    assert text.count(extra)==2 and text.count('8p 8p 8p 32p')==1
    deck.write_text(text.replace('8p 8p 8p 32p','6p 6p 6p 24p'))
    m['columns'].extend(['floor_gate','floor_mid','floor_reset'])
    m.update(variant=variant,macro_sha256='3b2023c944c0af990e2bf8cd0b8e551b28d1a10ad54777e0e36ea1661bd6cc6f')
    for f in (deck,ring,src,Path(__file__)):m['hashes'][f.name]=sha(f)
    meta.write_text(json.dumps(m,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),*sys.argv[2:4],int(sys.argv[4]))
