"""Read back the SPICE branches separately from the SPEF conversion."""
from collections import defaultdict
import re

def check(netlist,spef,loaded=False):
    graph=defaultdict(set)
    capacitors=defaultdict(float)
    diodes=set()
    for row in netlist.splitlines():
        if row.startswith('Dad'):
            _,z,n,model,area,perim=row.split()
            assert [z,model,area,perim]==['0','diode_nd2ps_03v3','area=36p','pj=24u']
            assert n not in diodes
            diodes.add(n)
            continue
        name,a,b,v=row.split()
        if name.startswith('Rvt'):
            assert a!=b and b not in graph[a] and float(v)>0
            graph[a].add(b)
            graph[b].add(a)
        else:
            assert name.startswith('Cvt') and v.endswith('p') and a!=b
            for n in (a,b):
                if n!='0':
                    capacitors[n]+=float(v[:-1])
    nets={n:{'src_'+n.lower(),n.lower()} for n in ('VTAP','VTAN','VTBP','VTBN')}
    nets['VTAP'].add('atb_open')
    if loaded:
        for j in range(8):
            nets[f'SLS[{j}]']={f's{j}','de'[j%2]+str(j//2),f'ad_{j}_0',f'ad_{j}_1'}
    assert diodes=={v for g in nets.values() for v in g if v.startswith('ad_')}
    names={name:k for k,name in re.findall(r'^(\*\d+) (\S+)$',spef,re.M)}
    seen=set()
    for name,terminals in nets.items():
        node=min(terminals)
        pending=[node]
        tree=set()
        while pending:
            node=pending.pop()
            if node in tree:
                continue
            tree.add(node)
            pending.extend(graph[node]-tree)
        assert tree.isdisjoint(seen) and sum(len(graph[v]) for v in tree)==2*(len(tree)-1)
        assert {v for v in tree if not v.startswith('wire_')}==terminals
        seen.update(tree)
        cap,=re.findall(r'^\*D_NET '+re.escape(names[name])+r' (\S+)',spef,re.M)
        assert abs(sum(capacitors[n] for n in tree)-float(cap))<1e-5
    assert seen==set(graph) and capacitors.keys()<=seen

def controls(netlist,spef,loaded=False):
    check(netlist,spef,loaded)
    lines=netlist.splitlines()
    i=next(i for i,v in enumerate(lines) if v.startswith('Rvt'))
    j=next(i for i,v in enumerate(lines) if v.startswith('Cvt') and float(v.split()[-1][:-1])>.001)
    for bad in (lines[:i]+lines[i+1:],lines+[lines[j]], [v.replace('src_vtan','src_vtap') for v in lines]):
        try:
            check('\n'.join(bad),spef,loaded)
        except AssertionError:
            continue
        raise AssertionError('A routing fault went undetected')
