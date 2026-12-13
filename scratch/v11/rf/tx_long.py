"""Extend the unchanged TX clock circuit and retain a late 400 ns observation window."""
import json,sys
from pathlib import Path
from tx_clock import build as source,sha,here
def build(dest):
    source(dest,here/'evidence/tx-select/tx16.json',16)
    f=dest/'inputs.json'
    m=json.loads(f.read_text())
    deck=dest/'tb.cir'
    assert deck.read_bytes()==(here/'evidence/txplay16/tb.cir').read_bytes()
    t=m['enable_ns']
    old=f'tran 500n {t+325}n 0 2u'
    assert deck.read_text().count(old)==1
    # Preserve solver steps. Only output samples after 420 ns are kept.
    deck.write_text(deck.read_text().replace(old,f'tran 500n {t+825}n {t+420}n 2u'))
    m.update(start_ns=420,stop_ns=825)
    for p in [deck,Path(__file__)]:m['hashes'][p.name]=sha(p)
    f.write_text(json.dumps(m,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]))
