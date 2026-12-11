"""Replay the K8 SPICE scan with only the pll_cdr netlist replaced by GDS extraction."""
from pathlib import Path
import sys, json, hashlib
from unittest.mock import patch
root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root/'integration/killers'))
import run_k8
original=root/'analog/timing/generated/pll_ring.ext.spice'
read=Path.read_text
before,after=[Path(n+'/ring.spice').read_text() for n in ['old','new']]
assert 'XRING/N1 XRING/P1 VSS VSS nfet_03v3' in before
assert 'XRING/N1 XRING/P1 VSS VSS nfet_03v3' not in after
assert 'XRING.N1 XRING.P1 VSS VSS nfet_03v3' in original.read_text()
result={}
for chip in ['rf','wired']:
    def scan(net):
        replaced=[]
        def substitute(path,*args,**kwargs):
            if path.resolve()==original:
                replaced.append(path)
                return net
            return read(path,*args,**kwargs)
        with patch.object(Path,'read_text',substitute):
            out=run_k8.scan_spice_bulks(chip,Path.cwd())
        assert replaced==[original]
        return out
    prior=run_k8.scan_spice_bulks(chip,Path.cwd())
    control=scan(before)
    candidate=scan(after)
    assert prior==control and not candidate['findings']
    assert candidate['mos_scanned']==prior['mos_scanned']-1 and candidate['blocks_scanned']==53
    fault=scan(after.replace(' VDD VDD pfet_03v3',' VDD FLOATING_TEST pfet_03v3',1))
    finding,=fault['findings']
    assert finding['master']=='pt_pll_ring' and finding['kind']=='floating_mos_bulk'
    result[chip]=dict(published=prior,v9=candidate,negative=finding)
result['sha256']={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [original,Path('old/ring.spice'),Path('new/ring.spice'),Path(run_k8.__file__)]}
print(json.dumps(result,indent=2))
