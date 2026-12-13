"""Extend the drain interval and select divider N without changing the source trace."""
import json,sys,re
from pathlib import Path
from observe import build as base,sha,startup
def build(dest,src,n,trace=None):
    assert n in (0,2)
    base(dest,src,trace)
    f=dest/'inputs.json'
    m=json.loads(f.read_text())
    deck=dest/'tb.cir'
    text=deck.read_text()
    line,=[s for s in text.splitlines() if s.startswith('Xobs ')]
    tokens=line.split()
    assert tokens[23:27]==['0','0','0','en']
    if n==2:tokens[24]='vdd'
    text=text.replace(line,' '.join(tokens))
    old=m['stop']
    m['stop']=old+20
    if trace is None:
        # Exactly 80 full 640 MHz pulses, then hold the input low.
        assert '681.25p 1562.5p)' in text
        line,=[l for l in text.splitlines() if l.startswith('Vph ')]
        wave=' '.join(line.split()[:3])+' PWL(0 0\n'
        for i in range(80):
            t=10+1.5625*i
            wave+=f'+ {t}n 0 {t+.1:.5f}n 2.96 {t+.78125}n 2.96 {t+.88125:.5f}n 0\n'
        text=text.replace(line,wave+'+ )')
    deck.write_text(text.replace(f'tran 10p {old}n',f'tran 10p {old+20}n'))
    m['divider_log2']=n
    for p in (deck,Path(__file__)):m['hashes'][p.name]=sha(p)
    f.write_text(json.dumps(m,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]),*sys.argv[4:])
