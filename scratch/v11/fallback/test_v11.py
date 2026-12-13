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
