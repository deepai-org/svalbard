"""Replay board playback with the SPARSE solver, preserving the rail generator."""
import json,sys,hashlib
from pathlib import Path
import board

def build(dest,corner,kind):
    assert kind=='sparse'
    board.build(dest,corner,'ramp')
    inp=dest/'inputs.json'
    info=json.loads(inp.read_text())
    deck=dest/'tb.cir'
    src=deck.read_text()
    assert src.count('.option klu method')==1
    deck.write_text(src.replace('.option klu method','.option sparse method'))
    info['board_case']=kind
    for f in (deck,Path(__file__)):
        info['hashes'][f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
    inp.write_text(json.dumps(info,indent=2)+'\n')

if __name__=='__main__':build(Path(sys.argv[1]).resolve(),sys.argv[2],'sparse')
