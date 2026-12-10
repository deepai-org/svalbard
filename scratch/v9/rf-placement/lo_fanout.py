"""Attach the shared receiver trunk and TX trunk to their physical LO ports."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('run',type=Path)
p.add_argument('tracks',type=Path)
p.add_argument('output',type=Path)
p.add_argument('--net-order', nargs=4, metavar='NET',
               help='route the four LO nets in this priority order')
a=p.parse_args()
if a.net_order and set(a.net_order) != {'LO_IP', 'LO_IN', 'LO_QP', 'LO_QN'}:
    p.error('--net-order must contain each of the four LO nets once')
data=json.loads(a.tracks.read_text())
if not data['trunks_pass'] or set(data['branches'])!={'rx_pair','lo_txbuf'}:
    raise ValueError('expected screened receiver and TX trunks')
a.output.mkdir(exist_ok=True)
nets=json.loads((a.run/'nets.json').read_text())
width=data.get('width_um',1.32)
reservations=[]
attachments=[]
for branch,info in data['branches'].items():
    for n,t in info['tracks'].items():
        f=a.output/(branch+'-'+n+'.json')
        path=[['Metal'+str(z),x,y] for z,x,y in t['path']]
        f.write_text(json.dumps(dict(net=n,path=path,width_um=[data.get('shield_width_um',width) if n.startswith('VSS') else width]*3)))
        reservations.append((n,f))
        if n.startswith('VSS'):continue
        for end in nets[n]['ends']:
            at_source=end[0]=='lo_ext'
            at_sink=end[0]=='lo_txbuf' if branch=='lo_txbuf' else end[0].startswith('rxmix_')
            if at_source or at_sink:
                attachments.append((branch,n,'/'.join(end),path[0] if at_source else path[-1]))
if a.net_order:
    attachments.sort(key=lambda entry: a.net_order.index(entry[1]))
results={}
for branch,n,port,end in attachments:
    name=branch+'-'+n+'-'+port.replace('/','_')
    f=a.output/(name+'.json')
    with f.open('w') as out:
        proc=subprocess.run([sys.executable,str(Path(__file__).with_name('draw_signal.py')),str(a.run),n,
            '--lo-width',str(width),'--source',port,'--lo-track-end',*map(str,end),'--pitch','.25','--margin','60',
            '--reserved',*[str(path) for key,path in reservations if key!=n]],stdout=out)
    r=json.loads(f.read_text())
    ok='path' in r and proc.returncode==0
    if ok:reservations.append((n,f))
    results[name]=dict(connected=ok,source_access=r['source_access'],trunk_access=r['sink_access'],
                       spacing_overlap_um2=r.get('spacing_overlap_um2'))
    (a.output/'results.json').write_text(json.dumps(results,indent=2))
if len(results)!=16:raise ValueError('expected two joins per net on each of two trunks')
raise SystemExit(not all(r['connected'] for r in results.values()))
