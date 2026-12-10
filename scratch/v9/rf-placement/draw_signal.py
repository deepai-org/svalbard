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
p.add_argument('--lo-track-end',nargs=3,metavar=('LAYER','X','Y'),help='connect a real LO terminal to a drawn trunk endpoint')
p.add_argument('--source-point',nargs=3,metavar=('LAYER','X','Y'),help='force every branch to share an exact terminal landing')
p.add_argument('--source',help='source terminal as instance/pin, e.g. pdn/BAR0')
p.add_argument('--sink',help='explicit sink terminal as instance/pin')
p.add_argument('--branch',type=int,help='sink index in the net terminal list, relative to source zero')
p.add_argument('--margin',type=float,default=100)
p.add_argument('--pitch',type=float,default=1)
p.add_argument('--gds',type=Path)
p.add_argument('--lo-control-gds',type=Path,help='keep standard routes 1.2 um away from streamed LO metal and shields')
p.add_argument('--align-sink',action='store_true',help='align tracks to the center of the largest sink shape')
p.add_argument('--anchor-um',type=float,nargs=2,metavar=('X','Y'),help='align the search grid to a known terminal access track')
p.add_argument('--reserved',type=Path,nargs='*',default=[],help='reserve previously drawn path geometry')
p.add_argument('--terminal-tapers',action='store_true',help='allow short default-width escapes on clock or reference macro pins')
p.add_argument('--lo-width',type=float,default=1.32)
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
if args.source:
    source=[e for e in ends if '/'.join(e)==args.source]
    if len(source)!=1:raise ValueError('source terminal missing or duplicated')
    ends=source+[e for e in ends if e!=source[0]]
all_ends=ends
if args.lo_track_end:
    if args.net not in ('LO_IP','LO_IN','LO_QP','LO_QN') or not args.source or args.branch or args.sink or args.source_point or args.align_sink or args.anchor_um:
        p.error('LO fanout requires a physical source terminal and a single track endpoint')
    ends=[ends[0],['trunk',args.net]]
    args.anchor_um=list(map(float,args.lo_track_end[1:]))
if args.sink:
    if args.branch is not None:p.error('choose sink name or index')
    matches=[i for i,end in enumerate(ends) if '/'.join(end)==args.sink]
    if len(matches)!=1 or matches[0]==0:p.error('sink must be a distinct terminal of this net')
    args.branch=matches[0]
if args.branch is not None:
    if not 1<=args.branch<len(ends):p.error('branch index out of range')
    ends=[ends[0],ends[args.branch]]
if len(ends)!=2: raise ValueError('this routing pass requires two terminals')
layers=['Metal3','Metal4','Metal5']
widths=[2.24,2.24,2.64] if args.net.startswith('LNA_') else [1.12,1.12,1.32]
if args.net.startswith('RAIL_'):
    widths=[1.,1.,1.]
if args.lo_track_end:widths=[args.lo_width]*3
pins=[]
pin_via={}
for inst,pin in ends:
    if inst=='trunk':
        layer,x,y=args.lo_track_end
        px,py=round(float(x)/unit),round(float(y)/unit)
        pins.append([(layers.index(layer),db.Box(px-1,py-1,px+1,py+1))])
        continue
    if inst=='pdn' or inst.startswith('antd_'):
        sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration/assembly'))
        from route_rc_gate import parse_def,parse_lef,pin_rects
        components,_=parse_def(run/'design.def',set())
        info=parse_lef([run/'lef'/(components[inst][0]+'.lef')])
        rects=pin_rects(components,info,inst,pin)
        result=[(layers.index(layer),db.Box(*(round(v/unit) for v in box)))
                for layer,*box in rects if layer in layers]
        if not result:
            low=[db.Box(*(round(v/unit) for v in box)) for layer,*box in rects if layer=='Metal2']
            if not inst.startswith('antd_') or len(low)!=1:
                raise ValueError(f'{inst}/{pin} requires an unsupported lower-layer pin landing')
            pin_via[len(pins)]=low[0]
            result=[(0,low[0])]
        pins.append(result)
        continue
    cell=instances[inst]
    master=masters[cell['master']]
    trans=db.Trans.from_s(cell['trans'])
    result=[]
    for layer,rect in master['pins'][pin]:
        if layer not in layers:continue
        box=db.Box(*(round((v+master['origin'][i%2])/unit) for i,v in enumerate(rect)))
        result.append((layers.index(layer),trans*box))
    pins.append(result)
if args.source_point:
    layer,x,y=args.source_point
    anchor=db.Point(round(float(x)/unit),round(float(y)/unit))
    pins[0]=[(z,b) for z,b in pins[0] if layers[z]==layer and b.contains(anchor)]
    if not pins[0]:raise ValueError('common source point lies outside the source pin')
    if args.align_sink or args.anchor_um:p.error('common source point sets the grid anchor')
    args.anchor_um=[float(x),float(y)]
if args.net.startswith('RAIL_') and len(pins[0])>8:
    sinkbox=db.Region([b for _,b in pins[1]]).bbox()
    def gap(zb):
        b=zb[1]
        return max(0,b.left-sinkbox.right,sinkbox.left-b.right)+max(0,b.bottom-sinkbox.top,sinkbox.bottom-b.top)
    nearest=min(gap(pair) for pair in pins[0])
    pins[0]=[pair for pair in pins[0] if gap(pair)<=nearest+round(30/unit)]
pinbox=db.Region([b for terminal in pins for z,b in terminal]).bbox()
step=round(args.pitch/unit)
window=pinbox.enlarged(round(args.margin/unit))
x0=window.left//step*step;y0=window.bottom//step*step
if args.align_sink:
    if args.anchor_um:p.error("select only one grid anchor")
    center=max((b for _,b in pins[1]),key=lambda box:box.area()).center()
    args.anchor_um=[center.x*unit,center.y*unit]
if args.anchor_um:
    ax,ay=(round(v/unit) for v in args.anchor_um)
    x0=ax+((window.left-ax)//step)*step
    y0=ay+((window.bottom-ay)//step)*step
if pin_via:
    if len(pin_via)!=1:raise ValueError('expected one M2 diode landing per branch')
    center=next(iter(pin_via.values())).center()
    x0=center.x+((window.left-center.x)//step)*step
    y0=center.y+((window.bottom-center.y)//step)*step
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
    for idx,((la,x,y),(lb,u,v)) in enumerate(zip(route['path'],route['path'][1:])):
        for layer in {la,lb}:
            if layer not in layers:continue
            half=route['width_um'][layers.index(layer)]/2 if la==lb else 0.45
            if idx in route.get('taper_steps', []) and la == lb:
                half = .22 if layer == 'Metal5' else .14
            box=[min(x,u)-half,min(y,v)-half,max(x,u)+half,max(y,v)+half]
            reserved[layer].insert(db.Box(*(round(t/unit) for t in box)))
keepout=db.Region()
if args.lo_track_end:
    blocks=read('floorplan')['blocks']
    rects=[b['rect'] for n,b in blocks.items() if n in ('qvco','lna') or n.startswith(('lna_ind','lna_deg'))]
    rects += [r for n,v in read('pads')['pads'].items() if n.startswith('pad_rf_') for r in v['footprint']]
    keepout=db.Region([db.Box(*(round(x/unit) for x in r)) for r in rects]).sized(round(200/unit))
free=[]
physical_obs=[]
lo_control=None
if args.lo_control_gds:
    if args.lo_track_end:p.error('LO clearance control is for other nets')
    lo_control=db.Layout()
    lo_control.read(str(args.lo_control_gds))
    if lo_control.dbu!=unit:raise ValueError('LO control uses different database units')
cut_shapes={n:shapes(n) for n in (38,40,41)}
via_clear={z:~mask(cut_shapes[n].sized(round((.45+.62)/unit))) for z,n in enumerate((40,41))}
for z,(metal,adjacent) in enumerate(((42,(38,40)),(46,(40,41)),(81,(41,)))):
    own=db.Region([b for idx,terminal in enumerate(pins) if idx not in pin_via for zz,b in terminal if zz==z])
    obs=(shapes(metal)-own)+reserved[layers[z]]+keepout
    for cut in adjacent:
        # Existing cuts inside the terminal already belong to this pin. A same-layer
        # wire may land there. New via arrays still avoid every existing cut.
        obs+=cut_shapes[cut]-cut_shapes[cut].inside(own)
    if z>=1:obs+=shapes(75).sized(round(2.3/unit))
    obs+=shapes(37)
    if lo_control is not None:
        idx=lo_control.find_layer(metal,0)
        if idx is not None:
            it=db.RecursiveShapeIterator(lo_control,lo_control.top_cell(),idx,window,True)
            obs+=db.Region(it).sized(round((1.2-.62)/unit))
    # Half a grid step on either side guarantees the entire inter-node segment clears.
    physical_obs.append(obs.merged())
    clearance=1.2 if args.lo_track_end else .62
    edge_guard=-1 if args.lo_track_end else math.ceil(step/2)
    free.append(~mask(obs.sized(round((widths[z]/2+clearance)/unit)+edge_guard)))
free=np.asarray(free)
def access(terminal):
    pts=set()
    for z,b in terminal:
        for j,i in np.argwhere(mask(db.Region(b)) & free[z]):
            pts.add((z,int(j),int(i)))
    return pts
starts,goals=map(access,pins)
if args.source_point:
    if (anchor.x-x0)%step or (anchor.y-y0)%step:
        if not args.terminal_tapers:raise ValueError('common source is off the routing grid')
        starts.clear()
    else:
        starts &= {(layers.index(args.source_point[0]),(anchor.y-y0)//step,(anchor.x-x0)//step)}
taper_ends={}
if not goals and (args.net.startswith('RAIL_') or args.terminal_tapers) and 1 not in pin_via:
    # Search short terminal escapes at the layer default width. The wide
    # route still needs a normal unobstructed grid node at the junction.
    for z,b in pins[1]:
        half=round((.22 if z==2 else .14)/unit)
        nearby=mask(db.Region(b.enlarged(round(5/unit)))) & free[z]
        for j,i in np.argwhere(nearby):
            x,y=x0+int(i)*step,y0+int(j)*step
            u=max(b.left+half,min(x,b.right-half))
            v=max(b.bottom+half,min(y,b.top-half))
            if (x==u)==(y==v) or b.width()<2*half or b.height()<2*half:continue
            wire=db.Box(min(x,u)-half,min(y,v)-half,max(x,u)+half,max(y,v)+half)
            if not (db.Region(wire).sized(round(.62/unit)) & physical_obs[z]).is_empty():continue
            key=(z,int(j),int(i))
            goals.add(key)
            taper_ends[key]=[layers[z],round(u*unit,4),round(v*unit,4)]
# Some macro pin rows already have 0.56 um edge spacing on M5. Limit
# that spacing allowance to other narrow pin rectangles of the source
# macro. Other metal, vias, reserved paths, and LO retain their clearance.
close_pins=db.Region()
source_name=ends[0][0]
if args.terminal_tapers and source_name in instances:
    inst=instances[source_name]
    master=masters[inst['master']]
    tr=db.Trans.from_s(inst['trans'])
    for pin_name,rects in master['pins'].items():
        if pin_name==ends[0][1]:continue
        for layer,rect in rects:
            if layer!='Metal5':continue
            box=tr*db.Box(*(round((v+master['origin'][i%2])/unit) for i,v in enumerate(rect)))
            if min(box.width(),box.height())==round(.44/unit) and max(box.width(),box.height())<=round(50/unit):
                close_pins.insert(box)
source_escapes={}
local_array_escapes=set()
if (args.lo_track_end or args.terminal_tapers) and not starts:
    for z,b in pins[0]:
        half=round((.22 if z==2 else .14)/unit)
        if min(b.width(),b.height())<2*half:continue
        destinations=[z]
        if z==2:destinations.append(1)
        for target_z in destinations:
            nearby=mask(db.Region(b.enlarged(round(8/unit)))) & free[target_z]
            for j,i in np.argwhere(nearby):
                x,y=x0+int(i)*step,y0+int(j)*step
                u=max(b.left+half,min(x,b.right-half))
                v=max(b.bottom+half,min(y,b.top-half))
                if args.terminal_tapers and args.source_point:
                    u,v=anchor.x,anchor.y
                    if not (b.left+half<=u<=b.right-half and b.bottom+half<=v<=b.top-half):continue
                if z!=target_z:
                    pad=db.Region(db.Box(x-450,y-450,x+450,y+450))
                    if not via_clear[1][j,i] or not (pad.sized(round(.62/unit)) & physical_obs[z]).is_empty():continue
                for corner in [(u,y),(x,v)]:
                    line=[(u,v)]
                    for pt in [corner,(x,y)]:
                        if pt!=line[-1]:line.append(pt)
                    if len(line)<2 and z==target_z:continue
                    narrow=db.Region()
                    for (ax,ay),(bx,by) in zip(line,line[1:]):
                        narrow.insert(db.Box(min(ax,bx)-half,min(ay,by)-half,max(ax,bx)+half,max(ay,by)+half))
                    collision=narrow.sized(round(.62/unit)) & physical_obs[z]
                    if not collision.is_empty():
                        if z!=2 or close_pins.is_empty() or not (collision-close_pins).is_empty():continue
                        if not (narrow.sized(round(.56/unit)) & physical_obs[z]).is_empty():continue
                    key=(target_z,int(j),int(i))
                    prefix=line[:-1] if z==target_z else line
                    source_escapes[key]=[[layers[z],round(ax*unit,4),round(ay*unit,4)] for ax,ay in prefix]
                    starts.add(key)
                    break
# For closely pitched M5 terminals, place the array at the terminal
# centerline, then use a short M4 neck to reach the wide routing grid.
if (args.lo_track_end or (args.terminal_tapers and not args.source_point)) and not starts:
    for z,b in pins[0]:
        if z != 2 or b.width() > round(.5/unit):continue
        x=b.center().x
        for y in range(b.bottom+220,b.top+1001,100):
            pad=db.Region(db.Box(x-220,y-450,x+220,y+450))
            if not (pad.sized(620) & (physical_obs[2]+physical_obs[1]+cut_shapes[41])).is_empty():continue
            start_y=min(b.top-220,max(b.bottom+220,y))
            neck=db.Region(db.Box(x-220,min(y,start_y)-220,x+220,max(y,start_y)+220))
            if not (neck.sized(620) & physical_obs[2]).is_empty():continue
            nearby=mask(db.Region(db.Box(x-3000,y-3000,x+3000,y+3000))) & free[1]
            for j,i in np.argwhere(nearby):
                key=(1,int(j),int(i))
                if key in starts:continue
                u,v=x0+int(i)*step,y0+int(j)*step
                for corner in ((u,y),(x,v)):
                    line=[(x,y)]
                    for pt in (corner,(u,v)):
                        if pt!=line[-1]:line.append(pt)
                    wire=db.Region()
                    for (ax,ay),(bx,by) in zip(line,line[1:]):
                        wire.insert(db.Box(min(ax,bx)-140,min(ay,by)-140,max(ax,bx)+140,max(ay,by)+140))
                    if not (wire.sized(620) & physical_obs[1]).is_empty():continue
                    prefix=[['Metal5',round(x*unit,4),round(start_y*unit,4)]]
                    if start_y!=y:prefix.append(['Metal5',round(x*unit,4),round(y*unit,4)])
                    prefix.extend([['Metal4',round(ax*unit,4),round(ay*unit,4)] for ax,ay in line[:-1]])
                    source_escapes[key]=prefix
                    local_array_escapes.add(key)
                    starts.add(key)
                    break
for idx,b in pin_via.items():
    pt=b.center()
    chosen=(0,(pt.y-y0)//step,(pt.x-x0)//step)
    metal2=(shapes(36)-db.Region(b))
    patch=db.Region(db.Box(pt.x-450,pt.y-450,pt.x+450,pt.y+450))
    if not (patch.sized(round(.32/unit)) & (metal2+cut_shapes[38])).is_empty():
        allowed=set()
    else:
        allowed={chosen}
    if idx==0:starts &= allowed
    else:goals &= allowed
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
            if 0 in pin_via:points.insert(0,['Metal2',*points[0][1:]])
            if 1 in pin_via:points.append(['Metal2',*points[-1][1:]])
            if key in taper_ends:
                endpoint=taper_ends[key]
                last=points[-1]
                z=key[0]
                default_width=.44 if z==2 else .28
                d+=(abs(endpoint[1]-last[1])+abs(endpoint[2]-last[2]))*rs[z]/default_width
                report['taper_steps']=[len(points)-1]
                points.append(endpoint)
            if path[0] in source_escapes:
                prefix=source_escapes[path[0]]
                points=prefix+points
                report['taper_steps']=[i for i in range(len(prefix)) if points[i][0]==points[i+1][0]] + [i+len(prefix) for i in report.get('taper_steps',[])]
                z=layers.index(prefix[0][0])
                length=sum(abs(a[1]-b[1])+abs(a[2]-b[2]) for a,b in zip(points[:len(prefix)],points[1:]))
                report['terminal_taper_um']=round(length,5)
                d+=sum((abs(a[1]-b[1])+abs(a[2]-b[2]))*rs[layers.index(a[0])]/(.44 if a[0]=='Metal5' else .28) for a,b in zip(points[:len(prefix)],points[1:]))
                if path[0] in local_array_escapes:
                    report['terminal_array']={'rows':2,'columns':1,'pad_um':[.44,.90],'cut_um':.26,'cut_pitch_um':.52}
                    report['terminal_array_step']=next(i for i in range(len(prefix)) if points[i][0]!=points[i+1][0])
                if z!=path[0][0]:d+=4.5/(2 if path[0] in local_array_escapes else 4)
            report.update(path=points,modeled_ohm=d+len(pin_via)*4.5/4)
            break
        z,j,i=key
        for zz,jj,ii in ((z,j,i+1),(z,j,i-1),(z,j+1,i),(z,j-1,i),(z+1,j,i),(z-1,j,i)):
            if not(0<=zz<3 and 0<=jj<ny and 0<=ii<nx and free[zz,jj,ii]):continue
            if z!=zz and not via_clear[min(z,zz)][j,i]:continue
            nd=d+(4.5/4 if z!=zz else rs[z]*args.pitch/widths[z])
            nk=(zz,jj,ii)
            if nd<scores.get(nk,float('inf')):
                scores[nk]=nd;pred[nk]=key;heapq.heappush(queue,(nd+heuristic(jj,ii),nd,nk))
if args.lo_track_end and 'path' in report:
    # Adjacent shield spacing can equal the rule exactly. Check the actual
    # swept polygons rather than adding half a routing grid pitch to that rule.
    wire=[db.Region() for _ in layers]
    for idx,((la,x,y),(lb,u,v)) in enumerate(zip(points,points[1:])):
        if idx==report.get("terminal_array_step"):continue  # both array pads checked locally above
        if idx in report.get("taper_steps",[]):continue  # checked at actual .62 um terminal clearance above
        for layer in {la,lb}:
            z=layers.index(layer)
            half=widths[z]/2 if la==lb else .45
            if source_escapes and path[0] in source_escapes and idx==len(source_escapes[path[0]])-1 and la!=lb and layer==la:continue
            rect=[min(x,u)-half,min(y,v)-half,max(x,u)+half,max(y,v)+half]
            wire[z].insert(db.Box(*(round(t/unit) for t in rect)))
    failed={}
    for z in range(3):
        hits=wire[z].merged().sized(round(1.2/unit)) & physical_obs[z]
        if not hits.is_empty():failed[layers[z]]=hits.area()*unit**2
    report['spacing_overlap_um2']=failed
    if failed:
        report['rejected_path']=report.pop('path')
print(json.dumps(report,indent=2))
sys.exit('path' not in report)
