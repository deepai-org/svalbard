"""Measure complete LO terminal-to-terminal paths after joining both fanouts and trunk."""
import argparse
import json
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('run',type=Path)
p.add_argument('tracks',type=Path)
p.add_argument('fanout',type=Path)
p.add_argument('output',type=Path)
a=p.parse_args()
data=json.loads(a.tracks.read_text())
branches=data['branches']
nets=json.loads((a.run/'nets.json').read_text())
result={}
for branch,info in branches.items():
    rows={}
    for net,t in info.get('tracks',{}).items():
        if net.startswith('VSS'):continue
        targets=[end for end in nets[net]['ends'] if end[0]=='lo_ext' or
                 (end[0]=='lo_txbuf' if branch=='lo_txbuf' else end[0].startswith('rxmix_'))]
        targets.sort(key=lambda end: end[0]!='lo_ext')
        if len(targets)!=2 or sum(end[0]=='lo_ext' for end in targets)!=1:raise ValueError((branch,net,targets))
        pieces=[]
        missing=[]
        fanouts=[]
        for inst,pin in targets:
            f=a.fanout/(branch+'-'+net+'-'+inst+'_'+pin+'.json')
            route=json.loads(f.read_text()) if f.exists() else {}
            fanouts.append(route)
            path=route.get('path')
            if not path:missing.append(inst+'/'+pin)
            pieces.append(path)
        if missing:
            rows[net]=dict(missing=missing)
            continue
        trunk=[['Metal'+str(z),x,y] for z,x,y in t['path']]
        src,sink=pieces
        if src[-1]!=trunk[0] or sink[-1]!=trunk[-1]:raise ValueError('fanout does not meet its trunk')
        path=src+trunk[1:]+list(reversed(sink[:-1]))
        lengths={l:0. for l in ('Metal3','Metal4','Metal5')}
        vias=0
        for (z,x,y),(zz,u,v) in zip(path,path[1:]):
            if z==zz:
                if x!=u and y!=v:raise ValueError('non-Manhattan wire')
                lengths[z]+=abs(x-u)+abs(y-v)
            else:
                if (x,y)!=(u,v) or abs(int(z[-1])-int(zz[-1]))!=1:raise ValueError('invalid via')
                vias+=1
        ohms=0.
        double_cuts=0
        for route in [*fanouts,dict(path=trunk,width_um=[data.get('width_um',1.32)]*3)]:
            for i,((z,x,y),(zz,u,v)) in enumerate(zip(route['path'],route['path'][1:])):
                if z!=zz:
                    cuts=4
                    if i==route.get('terminal_array_step'):
                        array=route['terminal_array']
                        cuts=array['rows']*array['columns']
                    double_cuts+=int(cuts==2)
                    ohms+=4.5/cuts
                else:
                    width=route['width_um'][int(z[-1])-3]
                    if i in route.get('taper_steps',[]):width=.44 if z=='Metal5' else .28
                    ohms+=(abs(x-u)+abs(y-v))*(.06 if z=='Metal5' else .09)/width
        rows[net]=dict(terminals=targets,length_um=round(sum(lengths.values()),4),
                       layer_um={k:round(v,4) for k,v in lengths.items()},via_arrays=vias,two_cut_arrays=double_cuts,modeled_path_ohm=round(ohms,4))
    pairs={}
    for a_net,b_net in [('LO_IP','LO_IN'),('LO_QP','LO_QN'),('LO_IP','LO_QP'),('LO_IN','LO_QN')]:
        if 'length_um' in rows.get(a_net,{}) and 'length_um' in rows.get(b_net,{}):
            pairs[a_net+'/'+b_net]=round(abs(rows[a_net]['length_um']-rows[b_net]['length_um']),4)
    result[branch]=dict(routes=rows,mismatch_um=pairs)
a.output.write_text(json.dumps(result,indent=2))
