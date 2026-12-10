"""Screen a shielded LO bundle corridor against placed GDS geometry. End fanouts are separate."""
import argparse
import heapq
import hashlib
import os
import json
import math
from pathlib import Path

import klayout.db as db
import numpy as np

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('run',type=Path)
p.add_argument('pins',type=Path)
p.add_argument('--grid-cache',type=Path,help='reuse a physical occupancy raster only if its inputs and grid settings match')
p.add_argument('--shared-rx',action='store_true',help='take the four receiver signals to one breakout near both mixers')
p.add_argument('--order',nargs='+')
p.add_argument('--separate-branches',action='store_true',help='reserve the occupied bundle width before routing the next branch')
p.add_argument('--turn-run',type=float,default=0,help='minimum straight run following a turn, in micrometers')
p.add_argument('--pitch',type=int,default=4)
p.add_argument('--width',type=float,default=1.32,help='drawn signal and shield width in microns')
p.add_argument('--shield-width',type=float,help='draw shields at a distinct width')
args=p.parse_args()
if args.shield_width is None:args.shield_width=args.width
if args.shield_width<.90:p.error('shield must enclose the 2x2 via pad')
if args.width<1.32:p.error('minimum LO width is 1.32 um')
step=args.pitch
# Four 1.32 um signals, three 1.32 um shields, six 1.2 um gaps.
span=4*args.width+3*args.shield_width+6*1.2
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
def build_grid():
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
    return free

def input_hash():
    h=hashlib.sha256()
    h.update(repr((2,step,span,pad,x0,y0,x1,y1,ban)).encode())
    with (args.run/'placed.gds').open('rb') as f:
        for buf in iter(lambda:f.read(1024*1024),b''):h.update(buf)
    return h.hexdigest()

key=input_hash() if args.grid_cache else None
free=None
if args.grid_cache and args.grid_cache.exists():
    with np.load(args.grid_cache,allow_pickle=False) as cached:
        if str(cached['key'])==key and cached['free'].shape==(3,ny,nx):
            free=cached['free']
if free is None:
    free=build_grid()
    if args.grid_cache:
        temp=args.grid_cache.with_name(args.grid_cache.name+'.'+str(os.getpid()))
        with temp.open('wb') as out:np.savez_compressed(out,key=key,free=free)
        temp.replace(args.grid_cache)
pins=json.loads(args.pins.read_text())
def access(block,radius=160):
    rects=[r['rect_um'] for k,rs in pins.items() if k.startswith(block+'/') for r in rs]
    x=sum((a+c)/2 for a,b,c,d in rects)/len(rects)
    y=sum((b+d)/2 for a,b,c,d in rects)/len(rects)
    i=round((x-x0)/step);j=round((y-y0)/step)
    margin=math.ceil(radius/step)
    points={}
    for z,dy,dx in np.argwhere(free[:,j-margin:j+margin+1,i-margin:i+margin+1]):
        jj,ii=int(j-margin+dy),int(i-margin+dx)
        dist=abs(x0+ii*step-x)+abs(y0+jj*step-y)
        if dist<=radius: points[(int(z),jj,ii)]=dist
    return points
def path(starts,ends):
    if not starts or not ends: return None
    ends_y=[k[1] for k in ends];ends_x=[k[2] for k in ends]
    ylo,yhi=min(ends_y),max(ends_y);xlo,xhi=min(ends_x),max(ends_x)
    def lower(k):
        z,j,i=k
        return step*(max(0,ylo-j,j-yhi)+max(0,xlo-i,i-xhi))
    # Offset tracks on the inside of two successive bends need at least
    # twice the outer-track offset. Reserve the full straight at each bend.
    turn_steps=max(1,math.ceil(args.turn_run/step))
    moves=((0,1),(1,0),(0,-1),(-1,0))
    dist={(*k,-1):v for k,v in starts.items()};pred={}
    q=[(v+lower(k[:3]),v,k) for k,v in dist.items()];heapq.heapify(q)
    best=float('inf');last=None
    while q:
        estimate,d,k=heapq.heappop(q)
        if d!=dist[k]: continue
        if estimate>=best: break
        z,j,i,heading=k
        if k[:3] in ends and d+ends[k[:3]]<best:best=d+ends[k[:3]];last=k
        options=[]
        for direction,(dy,dx) in enumerate(moves):
            if heading>=0 and (direction-heading)%4==2:continue
            count=turn_steps if heading!=direction else 1
            jj,ii=j+dy*count,i+dx*count
            if not(0<=jj<ny and 0<=ii<nx):continue
            if not all(free[z,j+dy*t,i+dx*t] for t in range(1,count+1)):continue
            options.append(((z,jj,ii,direction),count*step))
        for zz in (z-1,z+1):
            if 0<=zz<3 and free[zz,j,i]:options.append(((zz,j,i,heading),24))
        for nk,c in options:
            if d+c<dist.get(nk,float('inf')):
                dist[nk]=d+c;pred[nk]=k;heapq.heappush(q,(d+c+lower(nk[:3]),d+c,nk))
    if last is None:return None
    pts=[last]
    while pts[-1] in pred:pts.append(pred[pts[-1]])
    pts.reverse()
    return [[z+3,x0+i*step,y0+j*step] for z,j,i,_ in pts]

starts=access('lo_ext')
out=dict(width_um=args.width,shield_width_um=args.shield_width,turn_run_um=args.turn_run,bundle_um=span,pitch_um=step,free_grid_points=[int(v.sum()) for v in free],source_access=len(starts),sinks={})
sinks=['rx_pair','lo_txbuf'] if args.shared_rx else ['rxmix_i','rxmix_q','lo_txbuf']
order=args.order or sinks
if sorted(order)!=sorted(sinks):p.error('order must visit each sink exactly once')
for n in order:
    if n=='rx_pair':
        i_access=access('rxmix_i',300)
        q_access=access('rxmix_q',300)
        ends={k:max(i_access[k],q_access[k]) for k in i_access.keys() & q_access.keys()}
    else:
        ends=access(n)
    route=path(access('lo_ext') if args.separate_branches else starts,ends)
    out['sinks'][n]=dict(access=len(ends),path=route)
    if args.separate_branches and route:
        for a,b in zip(route,route[1:]):
            z,x,y=a;zz,xx,yy=b
            # Both centerlines may offset an outer lane at a turn.
            clearance=2*pad+step/2
            i=max(0,math.ceil((min(x,xx)-clearance-x0)/step))
            j=max(0,math.ceil((min(y,yy)-clearance-y0)/step))
            k=min(nx-1,math.floor((max(x,xx)+clearance-x0)/step))
            l=min(ny-1,math.floor((max(y,yy)+clearance-y0)/step))
            for layer in {z,zz}:free[layer-3,j:l+1,i:k+1]=False
print(json.dumps(out))
