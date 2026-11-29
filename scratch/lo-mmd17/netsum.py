import sys,re,collections
from heapq import heappush,heappop
f=sys.argv[1]
root=lambda n: re.sub(r'\.[tn]\d+$','',n)
adj=collections.defaultdict(list); dev=collections.defaultdict(list); C=collections.Counter()
for l in open(f):
    p=l.split()
    if not p: continue
    if p[0][0]=='R' and len(p)>=4:
        try: r=float(p[3])
        except: continue
        adj[p[1]].append((p[2],r)); adj[p[2]].append((p[1],r))
    elif p[0][0]=='X':
        i=next(j for j,x in enumerate(p) if '=' in x); m=p[i-1]
        w=next((x[2:] for x in p if x.startswith('w=')),'')
        for t,n in zip('dgsb',p[1:i-1]): dev[root(n)].append((n,t,m,w))
    elif p[0][0]=='C' and len(p)>=4:
        try: c=float(p[3].rstrip('fF'))*(1 if p[3].endswith('f') else 1)
        except: continue
        for n in p[1:3]: C[root(n)]+=0
res=[]
for net,ds in dev.items():
    terms=[n for n,t,m,w in ds if t!='b']
    if len(terms)<2: continue
    # max over terminals of min distance from any terminal: use 'eccentricity' = max shortest path from first gate-driving? take spread = max pairwise via dijkstra from each driver (d/s terms)
    def dj(s):
        D={s:0};h=[(0,s)]
        while h:
            d,u=heappop(h)
            if d>D.get(u,1e18): continue
            for v,r in adj[u]:
                if d+r<D.get(v,1e18): D[v]=d+r; heappush(h,(d+r,v))
        return D
    src=[n for n,t,m,w in ds if t in 'ds']
    if not src: continue
    D=dj(src[0]); worst=max(D.get(n,0) for n in terms)
    big=max((float(w.rstrip('u')) if w else 0) for n,t,m,w in ds)
    res.append((worst,net,len(ds),big))
for x in sorted(res,reverse=True)[:int(sys.argv[2]) if len(sys.argv)>2 else 30]: print('%8.1f  %-22s ndev=%d maxw=%s'%x)
