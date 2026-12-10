"""Screen a shielded LO bundle corridor against placed GDS geometry. End fanouts are separate."""
import argparse
import heapq
import json
import math
from pathlib import Path

import klayout.db as db
import numpy as np

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('run',type=Path)
p.add_argument('pins',type=Path)
p.add_argument('--pitch',type=int,default=4)
args=p.parse_args()
step=args.pitch
# Four 1.32 um signals, three 1.32 um shields, six 1.2 um gaps.
span=7*1.32+6*1.2
pad=span/2+1.2
x0,y0,x1,y1=450,450,3480,4668
nx=(x1-x0)//step+1;ny=(y1-y0)//step+1
ly=db.Layout()
ly.read(str(args.run/'placed.gds'))
top=ly.cell('pt_chip_top')
fp=json.loads((args.run/'floorplan.json').read_text())['blocks']
pads=json.loads((args.run/'pads.json').read_text())['pads']
ban=[v['rect'] for n,v in fp.items() if n in ('qvco','lna') or n.startswith(('lna_ind','lna_deg'))]
ban.extend(r for n,v in pads.items() if n.startswith('pad_rf_') for r in v['footprint'])
def mark(acc,box,halo):
    a,b,c,d=box
    i=max(0,math.ceil((a-halo-x0)/step));j=max(0,math.ceil((b-halo-y0)/step))
    k=min(nx-1,math.floor((c+halo-x0)/step));l=min(ny-1,math.floor((d+halo-y0)/step))
    if i<=k and j<=l:
        acc[j,i]+=1;acc[l+1,i]-=1;acc[j,k+1]-=1;acc[l+1,k+1]+=1
free=[]
for layers in [(42,38,40),(46,40,41),(81,41,75)]:
    diff=np.zeros((ny+1,nx+1),dtype=np.int32)
    for box in ban: mark(diff,box,200+pad+step/2)
    for layer in layers:
        li=ly.find_layer(layer,0)
        if li is None: continue
        it=top.begin_shapes_rec(li)
        while not it.at_end():
            shape=it.shape()
            if shape.is_box():
                boxes=[it.trans()*shape.box]
            elif shape.is_polygon() or shape.is_simple_polygon() or shape.is_path():
                boxes=[it.trans()*piece.bbox() for piece in shape.polygon.decompose_trapezoids()]
            else:
                boxes=[]
            for b in boxes:
                mark(diff,[v*ly.dbu for v in (b.left,b.bottom,b.right,b.top)],pad+step/2)
            it.next()
    free.append(diff.cumsum(axis=0).cumsum(axis=1)[:ny,:nx]==0)
free=np.array(free)
pins=json.loads(args.pins.read_text())
def access(block):
    rects=[r['rect_um'] for k,rs in pins.items() if k.startswith(block+'/') for r in rs]
    x=sum((a+c)/2 for a,b,c,d in rects)/len(rects)
    y=sum((b+d)/2 for a,b,c,d in rects)/len(rects)
    i=round((x-x0)/step);j=round((y-y0)/step)
    margin=math.ceil(160/step)
    points={}
    for z,dy,dx in np.argwhere(free[:,j-margin:j+margin+1,i-margin:i+margin+1]):
        jj,ii=int(j-margin+dy),int(i-margin+dx)
        dist=abs(x0+ii*step-x)+abs(y0+jj*step-y)
        if dist<=160: points[(int(z),jj,ii)]=dist
    return points
def path(starts,ends):
    if not starts or not ends: return None
    ends_y=[k[1] for k in ends];ends_x=[k[2] for k in ends]
    ylo,yhi=min(ends_y),max(ends_y);xlo,xhi=min(ends_x),max(ends_x)
    def lower(k):
        z,j,i=k
        return step*(max(0,ylo-j,j-yhi)+max(0,xlo-i,i-xhi))
    dist=dict(starts);pred={};q=[(v+lower(k),v,k) for k,v in starts.items()];heapq.heapify(q)
    best=float('inf');last=None
    while q:
        estimate,d,k=heapq.heappop(q)
        if d!=dist[k]: continue
        if estimate>=best: break
        if k in ends and d+ends[k]<best:best=d+ends[k];last=k
        z,j,i=k
        for zz,jj,ii,c in ((z,j,i+1,step),(z,j,i-1,step),(z,j+1,i,step),(z,j-1,i,step),(z+1,j,i,24),(z-1,j,i,24)):
            if not(0<=zz<3 and 0<=jj<ny and 0<=ii<nx and free[zz,jj,ii]): continue
            nk=(zz,jj,ii)
            if d+c<dist.get(nk,float('inf')):
                dist[nk]=d+c;pred[nk]=k;heapq.heappush(q,(d+c+lower(nk),d+c,nk))
    if last is None:return None
    pts=[last]
    while pts[-1] in pred:pts.append(pred[pts[-1]])
    pts.reverse()
    return [[z+3,x0+i*step,y0+j*step] for z,j,i in pts]
starts=access('lo_ext')
out=dict(bundle_um=span,pitch_um=step,free_grid_points=[int(v.sum()) for v in free],source_access=len(starts),sinks={})
for n in ('rxmix_i','rxmix_q','lo_txbuf'):
    ends=access(n)
    out['sinks'][n]=dict(access=len(ends),path=path(starts,ends))
print(json.dumps(out))
