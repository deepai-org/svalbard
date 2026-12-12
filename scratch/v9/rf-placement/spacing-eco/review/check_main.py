"""Require the complete main deck and compare it with the rejected layout."""
from pathlib import Path
import gzip
import json
import sys
import xml.etree.ElementTree as ET
from read_drc import check

if not __debug__:
    raise RuntimeError('Assertions required')
here=Path(__file__).resolve().parent
ref=here.parents[4]/'projects/programmable_transceiver_platform/integration/signoff/eco/rf-ground-link.sha256'
hashes={p:h for h,p in map(str.split,ref.read_text().splitlines())}
rejected='d1209c1b235bb58faf70d2fc72c5bc9c6f5e6854c4b4290d5b2b97efca58cf74'
folders={'rejected_main':(rejected,585),'chip_main':(hashes['chip/pt_chip_top.gds'],0),
         'final_filled_main':(hashes['fill/analog_filled.gds'],0)}

def verify(root,tag):
    gds,count=folders[tag]
    folder=root/tag
    report=check(folder,gds,'main',count)
    assert report==json.loads((folder/'recount.json').read_text())
    with gzip.open(folder/'report.lyrdb.gz') as stream:
        names=[x.text for x in ET.parse(stream).findall('./categories/category/name')]
    assert len(names)==737 and all(names)
    if count:
        assert report['report']=='d5b93e3168777cc854338139e1116c8078d3ebf7db459807897042739cd312bd'
        assert len(report['rules'])==9
        try:
            check(folder,gds,'main',0)
        except ValueError as error:
            assert 'unexpected findings' in str(error)
        else:
            raise AssertionError('Rejected layout passed zero-marker screen')
    print(tag,gds[:8],len(names),'categories,',count,'markers')
    return sorted(names)

if __name__=='__main__':
    reference=verify(here/'drc','rejected_main')
    if len(sys.argv)==1:
        for tag in ('chip_main','final_filled_main'):
            assert verify(here/'drc',tag)==reference
    else:
        assert len(sys.argv)==3 and sys.argv[2] in ('chip_main','final_filled_main')
        assert verify(Path(sys.argv[1]),sys.argv[2])==reference
