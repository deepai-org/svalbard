"""Scale each distributed branch to its independently extracted path resistance."""
from pathlib import Path
import json,sys

def scale(deck,targets):
    rows=deck.splitlines(keepends=True)
    graph={}
    for index,row in enumerate(rows):
        if not row.startswith('Rw'):continue
        name,a,b,r=row.split()
        for u,v in ((a,b),(b,a)):
            graph.setdefault(u,[]).append((v,index,float(r)))
    used=set()
    for net,target in targets.items():
        suffix=net[3:].lower()
        root='lo'+suffix
        assert len(graph[root])==2
        assert abs(target['tx']+target['rx']-target['across'])<.001
        paths={}
        for node,k,r in graph[root]:
            stack=[(node,root,[(k,r)])]
            branch=[]
            ends=[]
            while stack:
                v,parent,path=stack.pop()
                index,res=path[-1]
                assert index not in used
                used.add(index)
                branch.append((index,res))
                if v in ('rx_'+suffix,'tx_'+suffix):
                    ends.append((v[:2],sum(x[1] for x in path)))
                for nxt,j,ohm in graph[v]:
                    if nxt!=parent:stack.append((nxt,v,path+[(j,ohm)]))
            (direction,total),=ends
            assert direction not in paths
            paths[direction]=total
            ratio=target[direction]/total
            for i,res in branch:
                rows[i]=rows[i].rsplit(' ',1)[0]+f' {ratio*res:.14g}\n'
        assert set(paths)=={'rx','tx'}
    assert len(used)==sum(row.startswith('Rw') for row in rows)
    return ''.join(rows)

if __name__=='__main__':
    here=Path(__file__).parent
    for c in ('min','max'):
        text=scale((here/c/'contact.spice').read_text(),json.loads((here/'width-targets.json').read_text()))
        out=Path(sys.argv[1])/('matched-'+c)
        out.mkdir(exist_ok=True)
        (out/'contact.spice').write_text(text)
