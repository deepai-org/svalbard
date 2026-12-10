"""Rank translated QVCO boxes meeting LO-01 by overlap with released blocks."""
import json
import sys
from pathlib import Path

blocks = json.loads(Path(sys.argv[1]).read_text())['blocks']
left,bottom,right,top = blocks['qvco']['bbox']
rows = []
for orient in ("N","S"):
 for x in range(1450,2600,10):
    for y in range(460,4000,10):
        west = x + (170 if orient=="N" else right-left-(3290.4-left))
        sy = y + (1761.12-bottom if orient=="N" else top-1761.12)
        clearance = min(abs(sy-pad) for pad in (1822.5,2033.5,4354.5,4565.5))
        if west<1700 or clearance<1000:
            continue
        collisions = []
        area = 0
        for name, block in blocks.items():
            if name=='qvco':
                continue
            a,b,c,d = block['bbox']
            w = min(x+right-left,c)-max(x,a)
            h = min(y+top-bottom,d)-max(y,b)
            if min(w,h)>0:
                area += w*h
                collisions.append(name)
        rows.append((len(collisions),round(area,3),abs(x-left)+abs(y-bottom),x,y,round(clearance,3),orient,collisions))
print(json.dumps(sorted(rows)[:10],indent=2))
