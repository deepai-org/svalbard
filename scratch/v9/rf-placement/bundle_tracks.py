"""Expand a Manhattan LO corridor into seven tracks and check their physical spacing."""
import argparse
import itertools
import json
from pathlib import Path

import klayout.db as db

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('corridor',type=Path)
p.add_argument('output',type=Path)
p.add_argument('--receiver-pairs',action='store_true',help='draw only the netlist pair and its shields on each receiver branch')
p.add_argument('--run',type=Path,help='check the generated trunk polygons against placed.gds and RF keepouts')
args=p.parse_args()
data=json.loads(args.corridor.read_text())
names=['LO_IP','VSS_1','LO_IN','VSS_2','LO_QP','VSS_3','LO_QN']
spacing=1200
width=round(data.get('width_um',1.32)*1000)
shield_width=round(data.get('shield_width_um',width/1000)*1000)
track_pitch=(width+shield_width)//2+spacing

geometry=None
if args.run:
    geometry=db.Layout()
    geometry.read(str(args.run/'placed.gds'))
    top=geometry.cell('pt_chip_top')
    if geometry.dbu!=.001:raise ValueError('expected one-nanometer database units')
    blocks=json.loads((args.run/'floorplan.json').read_text())['blocks']
    pads=json.loads((args.run/'pads.json').read_text())['pads']
    protected=[b['rect'] for n,b in blocks.items() if n in ('qvco','lna') or n.startswith(('lna_ind','lna_deg'))]
    protected += [r for n,v in pads.items() if n.startswith('pad_rf_') for r in v['footprint']]
    keepout=db.Region([db.Box(*(round(t*1000) for t in box)) for box in protected]).sized(200000)


def vector(a,b):
    dx,dy=b[1]-a[1],b[2]-a[2]
    if dx and dy:raise ValueError('non-Manhattan corridor')
    return ((dx>0)-(dx<0),(dy>0)-(dy<0))


combined={n:{z:db.Region() for z in (3,4,5)} for n in names}


def draw(path,lanes):
    centers=[(z,round(x*1000),round(y*1000)) for z,x,y in path]
    # Offset the full straight segment at a bend. Offsetting intermediate
    # raster points independently can make the inner lane double back.
    vertices=[]
    for point in centers:
        if len(vertices)>=2 and vertices[-2][0]==vertices[-1][0]==point[0] and vector(vertices[-2],vertices[-1])==vector(vertices[-1],point):
            vertices[-1]=point
        else:vertices.append(point)
    centers=vertices
    directions=[vector(a,b) for a,b in zip(centers,centers[1:])]
    directions=[v if v!=(0,0) else None for v in directions]
    tracks={}
    metal={}
    for idx,name in enumerate(lanes):
        offset=(idx-len(lanes)//2)*track_pitch
        pts=[]
        prev=None
        for i,(z,x,y) in enumerate(centers):
            if i>0 and directions[i-1]:prev=directions[i-1]
            nxt=next((v for v in directions[i:] if v),prev)
            tangents=set(v for v in (prev,nxt) if v)
            if len(tangents)==2 and tuple(-v for v in prev)==nxt:
                raise ValueError('corridor reverses direction')
            xx=x-offset*sum(dy for dx,dy in tangents)
            yy=y+offset*sum(dx for dx,dy in tangents)
            point=(z,xx,yy)
            if pts and point==pts[-1]:continue
            if len(pts)>=2 and pts[-2][0]==pts[-1][0]==z and vector(pts[-2],pts[-1])==vector(pts[-1],point):
                pts[-1]=point
            else:pts.append(point)
        regions={z:db.Region() for z in (3,4,5)}
        length={z:0 for z in regions}
        vias=[]
        for (z,x,y),(zz,xx,yy) in zip(pts,pts[1:]):
            if z!=zz:
                if (x,y)!=(xx,yy) or abs(z-zz)!=1:raise ValueError('invalid layer change')
                vias.append([min(z,zz),x/1000,y/1000])
                for l in (z,zz):regions[l].insert(db.Box(x-450,y-450,x+450,y+450))
            else:
                if x!=xx and y!=yy:raise ValueError('diagonal lane')
                h=(shield_width if name.startswith('VSS') else width)//2
                regions[z].insert(db.Box(min(x,xx)-h,min(y,yy)-h,max(x,xx)+h,max(y,yy)+h))
                length[z]+=abs(xx-x)+abs(yy-y)
        metal[name]={z:r.merged() for z,r in regions.items()}
        for layer,r in metal[name].items():combined[name][layer]+=r
        tracks[name]=dict(path=[[z,x/1000,y/1000] for z,x,y in pts],length_um={z:v/1000 for z,v in length.items()},via_arrays=vias)
    conflicts=[]
    for a,b in itertools.combinations(lanes,2):
        for z in (3,4,5):
            gaps=metal[a][z].separation_check(metal[b][z],spacing)
            overlaps=metal[a][z]&metal[b][z]
            if not gaps.is_empty() or not overlaps.is_empty():
                conflicts.append(dict(a=a,b=b,layer=z,spacing_markers=gaps.count(),overlap_um2=overlaps.area()/1e6))
    allmetal={z:db.Region() for z in (3,4,5)}
    for regions in metal.values():
        for z,r in regions.items():allmetal[z]+=r
    placed_conflicts=[]
    if geometry is not None:
        for z,layers in ((3,(42,38,40)),(4,(46,40,41,75)),(5,(81,41,75))):
            r=allmetal[z].merged()
            if r.is_empty():continue
            bad_ko=r & keepout
            if not bad_ko.is_empty():placed_conflicts.append(dict(layer=z,kind='200um_RF_keepout',count=bad_ko.count()))
            search=r.sized(1200)
            for layer in layers:
                li=geometry.find_layer(layer,0)
                if li is None:continue
                shapes=db.Region(top.begin_shapes_rec_overlapping(li,search.bbox()))
                overlap=search & shapes
                if not overlap.is_empty():placed_conflicts.append(dict(layer=z,kind=f'GDS_{layer}/0',count=overlap.count()))
    return dict(tracks=tracks,conflicts=conflicts,placed_conflicts=placed_conflicts,
                physical_obstacles_checked=geometry is not None)

out={}
for sink,route in data['sinks'].items():
    lanes=names
    if args.receiver_pairs and sink.startswith('rxmix_'):
        if not args.run:p.error('receiver branch selection requires the placed netlist')
        nets=json.loads((args.run/'nets.json').read_text())
        signals=[name for name in names if name.startswith('LO_') and any(end[0]==sink for end in nets[name]['ends'])]
        if len(signals)!=2:raise ValueError(f'{sink} must receive one external LO pair')
        lanes=['VSS_1',signals[0],'VSS_2',signals[1],'VSS_3']
    out[sink]=draw(route['path'],lanes) if route['path'] else dict(no_corridor=True)
assembly_conflicts=[]
for a,b in itertools.combinations(names,2):
    if a.startswith('VSS') and b.startswith('VSS'):continue
    for z in (3,4,5):
        ra=combined[a][z].merged();rb=combined[b][z].merged()
        overlap=ra & rb
        gaps=ra.separation_check(rb,spacing)
        if not overlap.is_empty() or not gaps.is_empty():
            assembly_conflicts.append(dict(a=a,b=b,layer=z,spacing_markers=gaps.count(),overlap_um2=overlap.area()/1e6))
complete=(set(out) in ({'rxmix_i','rxmix_q','lo_txbuf'},{'rx_pair','lo_txbuf'}) and
          all(b.get('tracks') and b.get('physical_obstacles_checked') and not b['conflicts']
              and not b['placed_conflicts'] for b in out.values()) and not assembly_conflicts)
out={'width_um':width/1000,'shield_width_um':shield_width/1000,'branches':out,'combined_spacing_conflicts':assembly_conflicts,'trunks_pass':bool(complete)}
args.output.write_text(json.dumps(out,indent=2)+'\n')
