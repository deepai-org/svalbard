"""Changing a DEF wire's status must preserve every parsed route point, width and via."""
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration/assembly'))
from route_rc_gate import parse_def

for filename in sys.argv[1:]:
    p=Path(filename)
    content=p.read_text()
    head,section=re.split(r'(?m)^NETS ',content,maxsplit=1)
    nets,end=section.split('END NETS',1)
    names=set(re.findall(r'(?m)^[ \t]*- (\S+)',nets))
    reference=parse_def(p,names)
    assert any(v['segs'] for v in reference[1].values())
    with tempfile.TemporaryDirectory() as tmp:
        for status in ('FIXED','COVER'):
            mutated,n=re.subn(r'\+ ROUTED\b','+ '+status,nets)
            assert n>0
            test=Path(tmp)/'status.def'
            test.write_text(head+'NETS '+mutated+'END NETS'+end)
            assert parse_def(test,names)==reference, (p,status)
    print(f'{p}: verified all {len(names)} nets with ROUTED, FIXED and COVER wire status')
