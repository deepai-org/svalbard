"""Apply A's exact width-only keeper experiment to the FF RF replay."""
from pathlib import Path
import hashlib,json,sys
import nodes

def build(dest):
    nodes.build(dest,'ff')
    ring=dest/'pt_pll_ring.rc.spice'
    ids=set('X11 X182 X189 X245 X258 X317 X331 X380 X422 X473 X503 X536 X601 X612 X660 X745'.split())
    rows=ring.read_text().splitlines(True)
    for i,line in enumerate(rows):
        fields=line.split()
        if not fields or fields[0] not in ids:continue
        ids.remove(fields[0])
        assert fields[2].startswith(('XRING.N','XRING.P'))
        w={'nfet_03v3':1,'pfet_03v3':2}[fields[5]]
        assert f' w={w}u ' in line
        rows[i]=line.replace(f' w={w}u ',f' w={2*w}u ')
    assert not ids
    ring.write_text(''.join(rows))
    digest=hashlib.sha256(ring.read_bytes()).hexdigest()
    assert digest=='3c62caf1f511ecddd33f123abc79b5d3c436eaad4d68e421fa5b6df23a54bcdf'
    inp=dest/'inputs.json'
    m=json.loads(inp.read_text())
    m['hashes'][ring.name]=digest
    m['hashes']['keeper.py']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    m['diagnostic']='keeper widths doubled with v9 parasitics'
    inp.write_text(json.dumps(m,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]))
