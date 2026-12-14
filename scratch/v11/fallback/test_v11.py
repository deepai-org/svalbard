"""Check each archived record and the signoff/precheck rejection controls."""
import sys
from pathlib import Path
from review_v11 import render,records,compare,review
from negative import test
root=Path(sys.argv[1])
text=render(root)
for chip in review.pins:test(root,chip)
for tag,entries in records(text).items():
    a,b=text.split('## '+tag+'\n')
    for name,digest in entries.items():
        row=f'| {name} | `{digest}` |'
        for mod in ('',row+'\n'+row,row.replace(digest,'0'*64)):
            corrupt=a+'## '+tag+'\n'+b.replace(row,mod,1)
            try:compare(corrupt)
            except ValueError:continue
            raise ValueError('accepted altered '+tag+' '+name)
    print(tag,'30 missing, duplicated or altered record controls rejected')

from review_v11 import verify_log
for chip in review.pins:
    log=(Path(__file__).parent/(chip+'.log')).read_text()
    for old,new in [('READY:','FAILED:'),('"oas_ok": true','"oas_ok": false'),
                    ('"alarms": []','"alarms": ["bad"]'),('pt_'+chip+'/v8','pt_'+chip+'/v7'),
                    ('"req_regressions": []','"req_regressions": ["lost"]')]:
        assert log.count(old)==1
        try:verify_log(chip,log.replace(old,new))
        except ValueError:continue
        raise ValueError('accepted corrupt readback '+old)
    print(chip,'five release readback controls rejected')
