"""Write screened LO trunk and fanout paths as regular FIXED routes with explicit vias."""
import argparse
import json
import re
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
for name in ('source','tracks','fanout','output'):p.add_argument(name,type=Path)
p.add_argument('--tx-control',action='store_true',help='exercise only the TX branch on a placement control')
a=p.parse_args()
if a.source.resolve()==a.output.resolve():p.error('output must be distinct')
source=a.source.read_text()
data=json.loads(a.tracks.read_text())
if not data['trunks_pass']:raise ValueError('unscreened tracks')
sections=re.split(r'(?m)^(NETS \d+ ;\s*$|END NETS\s*$)',source)
if len(sections)!=5:raise ValueError('invalid NETS section')
header=sections[0]
def add(section,entry):
    global header
    pattern=rf'(?m)^{section} (\d+) ;'
    if re.search(pattern,header):
        header=re.sub(pattern,lambda m:section+' '+str(int(m[1])+1)+' ;',header,count=1)
        header=header.replace('END '+section,entry+'\nEND '+section,1)
    else:
        pos=header.index('NONDEFAULTRULES ' if section=='VIAS' and 'NONDEFAULTRULES ' in header else 'COMPONENTS ')
        header=header[:pos]+section+' 1 ;\n'+entry+'\nEND '+section+'\n'+header[pos:]
add('VIAS','''- HMC_Via4_1X2
  + RECT Metal4 ( -220 -450 ) ( 220 450 )
  + RECT Via4 ( -130 -390 ) ( 130 -130 )
  + RECT Via4 ( -130 130 ) ( 130 390 )
  + RECT Metal5 ( -220 -450 ) ( 220 450 ) ;''')
width=round(data.get('width_um',1.32)*1000)
add('NONDEFAULTRULES','- LO_DRAWN\n'+'\n'.join('  + LAYER Metal'+str(z)+f' WIDTH {width} SPACING 1200' for z in range(1,6))+' ;')
sections[0]=header
for net in ('LO_IP','LO_IN','LO_QP','LO_QN'):
    wires=[]
    ports=set()
    for branch,b in data['branches'].items():
        if a.tx_control and branch!='lo_txbuf':continue
        path=[['Metal'+str(z),x,y] for z,x,y in b['tracks'][net]['path']]
        pieces=[dict(path=path)]
        attached=[]
        for file in sorted(a.fanout.glob(branch+'-'+net+'-*.json')):
            r=json.loads(file.read_text())
            if 'path' not in r:raise ValueError('missing terminal route '+file.name)
            port=tuple(r['terminals'][0])
            if r['path'][-1]!=(path[0] if port[0]=='lo_ext' else path[-1]):raise ValueError('wrong trunk end')
            attached.append(port);ports.add(port);pieces.append(r)
        if len(attached)!=2 or sum(pt[0]=='lo_ext' for pt in attached)!=1:raise ValueError('incomplete branch')
        for r in pieces:
            for i,((z,x,y),(zz,u,v)) in enumerate(zip(r['path'],r['path'][1:])):
                x,y,u,v=[round(q*1000) for q in (x,y,u,v)]
                if z==zz and (x==u)!=(y==v):
                    taper=' TAPER' if i in r.get('taper_steps',[]) else ''
                    wire=f'{z}{taper} ( {x} {y} ) ( {u} {v} )'
                elif z!=zz and (x,y)==(u,v):
                    via='HMC_Via4_1X2' if i==r.get('terminal_array_step') else 'HMC_Via'+min(z[-1],zz[-1])+'_2X2'
                    wire=f'{z} ( {x} {y} ) {via}'
                else:raise ValueError('invalid path geometry')
                if wire not in wires:wires.append(wire)
    def update(match):
        head=re.split(r'\s+\+\s+(?:ROUTED|FIXED|COVER)\b',match[0],1)[0].rstrip('; \t\n')
        expected=set(re.findall(r'\(\s*(\S+)\s+(\S+)\s*\)',head))
        if not ports<=expected or (not a.tx_control and ports!=expected):raise ValueError('incorrect DEF terminals')
        head=re.sub(r'\s*\+ NONDEFAULTRULE \S+','',head)
        return head+' + NONDEFAULTRULE LO_DRAWN\n    + FIXED '+'\n    NEW '.join(wires)+' ;'
    sections[2],n=re.subn(r'(?ms)^\s*- '+net+r'\s+.*?;[ \t]*$',update,sections[2])
    if n!=1:raise ValueError(net)
a.output.write_text(''.join(sections))
