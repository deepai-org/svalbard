import sys
from pathlib import Path
from decimal import Decimal as D,getcontext
from collections import defaultdict
sys.path.insert(0,str(Path(__file__).resolve().parents[3] / 'projects/programmable_transceiver_platform/integration/assembly'))
import route_rc_gate as g
getcontext().prec=60
limits=g.load_limits
g.load_limits=lambda *args:[r for r in limits(*args) if r['cls']=='RAIL_pll']
def resistance(self,a,b):
    i,j=self.idx[a],self.idx[b]
    adj=defaultdict(dict)
    for u,v,r in self.edges:
        if u==v:continue
        w=1/D(str(r))+adj[u].get(v,0)
        adj[u][v]=adj[v][u]=w
    while len(adj)>2:
        k=min((n for n in adj if n not in (i,j)),key=lambda n:len(adj[n]))
        neighbors=adj.pop(k)
        total=sum(neighbors.values())
        entries=list(neighbors.items())
        for pos,(u,w) in enumerate(entries):
            del adj[u][k]
            for v,z in entries[pos+1:]:
                val=adj[u].get(v,0)+w*z/total
                adj[u][v]=adj[v][u]=val
    ans=1/adj[i][j]
    print(sys.argv[1],a,b,ans)
    return float(ans)
g.Net.R=resistance
g.main()
