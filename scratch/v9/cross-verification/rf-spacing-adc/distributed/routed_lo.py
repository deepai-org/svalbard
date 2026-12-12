"""Replace nominal wires with distributed LO backbones from the candidate SPEF."""
from pathlib import Path
from collections import Counter,defaultdict
import hashlib,json,math,re,sys
source,spef,out=map(Path,sys.argv[1:])
s=spef.read_text()
assert '*C_UNIT 1 PF\n' in s and '*R_UNIT 1 OHM\n' in s
names={name:num for num,name in re.findall(r'^(\*\d+) (\S+)$',s,re.M)}
rows=source.read_text().splitlines()
nodes={}
graph=defaultdict(set)
models=[]
caps=[]
summary={}
for suffix in ['ip','in','qp','qn']:
    name='LO_'+suffix.upper()
    index=names[name]
    section,=re.findall(r'^\*D_NET '+re.escape(index)+r' ([^*]+\*CONN.*?)(?=^\*END)',s,re.M|re.S)
    total=float(section.split()[0])
    head,rest=section.split('*CAP')
    cap,res=rest.split('*RES')
    terminals={names['lo_ext']+':'+name:'lo'+suffix,names['lo_txbuf']+':'+suffix.upper():'tx_'+suffix,
               names['rxmix_'+suffix[0]]+':lo_'+suffix[1]:'rx_'+suffix}
    assert set(re.findall(r'^\*I (\S+) ',head,re.M))==terminals.keys()
    local=dict(terminals)
    edges=[]
    for line in res.strip().splitlines():
        _,a,b,r=line.split()
        assert float(r)>0
        for endpoint in (a,b):
            if endpoint not in local:
                assert endpoint.startswith(index+':')
                local[endpoint]='wire_'+suffix+'_'+endpoint.split(':')[1]
        graph[a].add(b); graph[b].add(a)
        edges.append((a,b,float(r)))
        models.append(f'Rw{len(models)} {local[a]} {local[b]} {r}')
    assert not nodes.keys()&local.keys()
    nodes.update(local)
    start=next(iter(terminals))
    paths={start:0}
    stack=[start]
    while stack:
        a=stack.pop()
        for b in graph[a]:
            if b not in paths:
                r,=[v for i,j,v in edges if {i,j}=={a,b}]
                paths[b]=paths[a]+r
                stack.append(b)
    assert paths.keys()==local.keys() and len(edges)==len(local)-1
    parts=[x.split()[1:] for x in cap.strip().splitlines()]
    for x in parts:
        if len(x)==3 and x[0] not in local:x[0],x[1]=x[1],x[0]
    assert all(len(x) in (2,3) and x[0] in local and float(x[-1])>=0 for x in parts)
    assert abs(sum(float(x[-1]) for x in parts)-total)<1e-5
    caps.extend(parts)
    summary[name]=dict(pF=total,segments=len(edges),path_ohm={v:paths[k] for k,v in terminals.items()})
    dummy='CW'+suffix+' lo'+suffix+' 0 22f'
    assert rows.count(dummy)==1
    rows.remove(dummy)
    xtx='XTX'+suffix+' txd lo'+suffix+' txs 0 nfet_03v3 w=10u l=0.28u m=4'
    assert rows.count(xtx)==1
    rows[rows.index(xtx)]=xtx.replace(' lo'+suffix+' ',' tx_'+suffix+' ')
shunt=defaultdict(float)
coupled=Counter()
for item in caps:
    a=item[0];v=float(item[-1])
    if len(item)==3 and item[1] in nodes:
        coupled[a,item[1],v]+=1
    else:
        shunt[a]+=v
pairs=0
for (a,b,v),count in coupled.items():
    assert a!=b and coupled[b,a,v]==count,(a,b,v,count)
    if a<b and v:
        models.append(f'Cc{pairs} {nodes[a]} {nodes[b]} {count*v:.14g}p')
        pairs+=1
assert pairs>0
for j,(a,v) in enumerate(shunt.items()):
    if v:models.append(f'Cg{j} {nodes[a]} 0 {v:.14g}p')
line='.subckt external_contact_lo loip loin loqp loqn vdd'
assert rows.count(line)==1
i=rows.index(line)
rows[i:i+1]=['.subckt external_contact_lo rx_ip rx_in rx_qp rx_qn vdd',*models]
out.mkdir(exist_ok=False)
(out/'contact.spice').write_text('\n'.join(rows)+'\n')
(out/'network.json').write_text(json.dumps(dict(source=hashlib.sha256(source.read_bytes()).hexdigest(),
    spef=hashlib.sha256(spef.read_bytes()).hexdigest(),mutual_pairs=pairs,summary=summary),indent=2))
