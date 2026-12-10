"""XT-01 external LO terminal rectangles and nearest protected footprint, in micrometres."""
import json
import math
import sys
from pathlib import Path
from klayout import db

root=Path(sys.argv[1])
fp=json.loads((root/'floorplan.json').read_text())['blocks']
masters=json.loads((root/'masters.json').read_text())
pads=json.loads((root/'pads.json').read_text())['pads']
orient={'N':'r0','W':'r90','E':'r270','S':'r180','FN':'m90','FS':'m0','FE':'m135','FW':'m45'}
sensitive={n:[v['rect']] for n,v in fp.items() if n in ('qvco','lna') or n.startswith(('lna_ind','lna_deg'))}
sensitive.update({n:v['footprint'] for n,v in pads.items() if n.startswith('pad_rf_')})
def distance(a,b):
    return math.hypot(max(a[0]-b[2],b[0]-a[2],0),max(a[1]-b[3],b[1]-a[3],0))
pins={}
for n,names in [('lo_ext',['LO_IP','LO_IN','LO_QP','LO_QN']),('lo_txbuf',['IP','IN','QP','QN']),('rxmix_i',['lo_p','lo_n']),('rxmix_q',['lo_p','lo_n'])]:
    f=fp[n]
    m=masters[f['master']]
    t=db.Trans.from_s(orient[f['orient']]+' 0,0')
    hull=t*db.Box(0,0,round(m['w']*1000),round(m['h']*1000))
    t=db.Trans(db.Vector(round(f['rect'][0]*1000)-hull.left,round(f['rect'][1]*1000)-hull.bottom))*t
    for pin in names:
        entries=[]
        for layer,rect in m['pins'][pin]:
            box=t*db.Box(*[round(x*1000) for x in rect])
            r=[x/1000 for x in (box.left,box.bottom,box.right,box.top)]
            d,obs=min((distance(r,b),name) for name,boxes in sensitive.items() for b in boxes)
            entries.append(dict(layer=layer,rect_um=r,nearest=obs,distance_um=round(d,3)))
        pins[n+'/'+pin]=entries
print(json.dumps(pins,indent=2))
