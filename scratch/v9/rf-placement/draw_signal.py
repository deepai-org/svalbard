"""Draw a two-terminal RF signal on a physical M3-M5 occupancy grid, with 2x2 vias."""
import argparse
import heapq
import json
import math
from pathlib import Path
import sys

import klayout.db as db
import numpy as np

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('run',type=Path)
p.add_argument('net')
p.add_argument('--branch',type=int,help='sink index in the net terminal list, relative to source zero')
p.add_argument('--margin',type=float,default=100)
p.add_argument('--pitch',type=float,default=1)
p.add_argument('--gds',type=Path)
p.add_argument('--reserved',type=Path,nargs='*',default=[],help='reserve previously drawn path geometry')
args=p.parse_args()
run=args.run
read=lambda name: json.loads((run/(name+'.json')).read_text())
layout=db.Layout()
layout.read(str(args.gds or run/'placed.gds'))
top=layout.cell('pt_chip_top')
unit=layout.dbu
masters=read('masters')
instances=read('place')['blocks'] | read('pads')['pads']
ends=read('nets')[args.net]['ends']
all_ends=ends
if args.branch is not None:
    if not 1<=args.branch<len(ends):p.error('branch index out of range')
    ends=[ends[0],ends[args.branch]]
if len(ends)!=2: raise ValueError('this routing pass requires two terminals')
layers=['Metal3','Metal4','Metal5']
widths=[2.24,2.24,2.64] if args.net.startswith('LNA_') else [1.12,1.12,1.32]
pins=[]
for inst,pin in ends:
    cell=instances[inst]
    master=masters[cell['master']]
    trans=db.Trans.from_s(cell['trans'])
    result=[]
    for layer,rect in master['pins'][pin]:
        if layer not in layers:continue
        box=db.Box(*(round((v+master['origin'][i%2])/unit) for i,v in enumerate(rect)))
        result.append((layers.index(layer),trans*box))
    pins.append(result)
pinbox=db.Region([b for terminal in pins for z,b in terminal]).bbox()
step=round(args.pitch/unit)
window=pinbox.enlarged(round(args.margin/unit))
x0=window.left//step*step;y0=window.bottom//step*step
nx=1+(window.right-x0)//step;ny=1+(window.top-y0)//step


def mask(region):
    out=np.zeros((ny,nx),bool)
    for piece in region.decompose_trapezoids_to_region().each():
        b=piece.bbox()
        i=max(0,math.ceil((b.left-x0)/step));j=max(0,math.ceil((b.bottom-y0)/step))
        k=min(nx-1,(b.right-x0)//step);l=min(ny-1,(b.top-y0)//step)
        if i<=k and j<=l:
            out[j:l+1,i:k+1]=True
    return out


def shapes(layer):
    index=layout.find_layer(layer,0)
    if index is None:return db.Region()
    it=db.RecursiveShapeIterator(layout,top,index,window,True)
    return (db.Region(it) & db.Region(window)).merged()


reserved={k:db.Region() for k in layers}
for prior in args.reserved:
    route=json.loads(prior.read_text())
    if route['net']==args.net:raise ValueError('duplicate reserved net')
    for (la,x,y),(lb,u,v) in zip(route['path'],route['path'][1:]):
        for layer in {la,lb}:
            half=route['width_um'][layers.index(layer)]/2 if la==lb else 0.45
            box=[min(x,u)-half,min(y,v)-half,max(x,u)+half,max(y,v)+half]
            reserved[layer].insert(db.Box(*(round(t/unit) for t in box)))
free=[]
cut_shapes={n:shapes(n) for n in (38,40,41)}
via_clear={z:~mask(cut_shapes[n].sized(round((.45+.62)/unit))) for z,n in enumerate((40,41))}
for z,(metal,adjacent) in enumerate(((42,(38,40)),(46,(40,41)),(81,(41,)))):
    own=db.Region([b for terminal in pins for zz,b in terminal if zz==z])
    obs=(shapes(metal)-own)+reserved[layers[z]]
    for cut in adjacent:
        # Existing cuts inside the terminal already belong to this pin. A same-layer
        # wire may land there. New via arrays still avoid every existing cut.
        obs+=cut_shapes[cut]-cut_shapes[cut].inside(own)
    if z>=1:obs+=shapes(75).sized(round(2.3/unit))
    obs+=shapes(37)
    # Half a grid step on either side guarantees the entire inter-node segment clears.
    free.append(~mask(obs.sized(round((widths[z]/2+.62)/unit)+math.ceil(step/2))))
free=np.asarray(free)
def access(terminal):
    pts=set()
    for z,b in terminal:
        for j,i in np.argwhere(mask(db.Region(b)) & free[z]):
            pts.add((z,int(j),int(i)))
    return pts
starts,goals=map(access,pins)
report=dict(net=args.net,terminals=ends,net_terminals=all_ends,source_access=len(starts),sink_access=len(goals),
            pitch_um=args.pitch,width_um=widths)
if starts and goals:
    gy0=min(j for z,j,i in goals); gy1=max(j for z,j,i in goals)
    gx0=min(i for z,j,i in goals); gx1=max(i for z,j,i in goals)
    rs=[.09,.09,.06]
    def heuristic(j,i):
        return (max(0,gy0-j,j-gy1)+max(0,gx0-i,i-gx1))*args.pitch*min(r/w for r,w in zip(rs,widths))
    scores={s:0. for s in starts}; pred={}
    queue=[(heuristic(j,i),0.,(z,j,i)) for z,j,i in starts];heapq.heapify(queue)
    while queue:
        _,d,key=heapq.heappop(queue)
        if scores[key]!=d:continue
        if key in goals:
            path=[key]
            while path[-1] in pred:path.append(pred[path[-1]])
            path.reverse()
            points=[]
            for k,(z,j,i) in enumerate(path):
                if 0<k<len(path)-1 and path[k-1][0]==z==path[k+1][0] and all(path[k+1][a]-path[k][a]==path[k][a]-path[k-1][a] for a in range(3)):continue
                points.append([layers[z],round((x0+i*step)*unit,4),round((y0+j*step)*unit,4)])
            report.update(path=points,modeled_ohm=d)
            break
        z,j,i=key
        for zz,jj,ii in ((z,j,i+1),(z,j,i-1),(z,j+1,i),(z,j-1,i),(z+1,j,i),(z-1,j,i)):
            if not(0<=zz<3 and 0<=jj<ny and 0<=ii<nx and free[zz,jj,ii]):continue
            if z!=zz and not via_clear[min(z,zz)][j,i]:continue
            nd=d+(4.5/4 if z!=zz else rs[z]*args.pitch/widths[z])
            nk=(zz,jj,ii)
            if nd<scores.get(nk,float('inf')):
                scores[nk]=nd;pred[nk]=key;heapq.heappush(queue,(nd+heuristic(jj,ii),nd,nk))
print(json.dumps(report,indent=2))
sys.exit('path' not in report)
