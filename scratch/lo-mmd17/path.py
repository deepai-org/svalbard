import sys,collections,re
from heapq import heappush,heappop
f,src,dst=sys.argv[1:4]
adj=collections.defaultdict(list)
for l in open(f):
    p=l.split()
    if p and p[0][0]=='R' and len(p)>=4:
        try: r=float(p[3])
        except: continue
        adj[p[1]].append((p[2],r,p[0])); adj[p[2]].append((p[1],r,p[0]))
D={src:0};P={};h=[(0,src)]
while h:
    d,u=heappop(h)
    if d>D[u]: continue
    for v,r,nm in adj[u]:
        if d+r<D.get(v,1e18): D[v]=d+r;P[v]=(u,r,nm); heappush(h,(d+r,v))
n=dst; out=[]
while n in P: u,r,nm=P[n]; out.append('%s %s->%s %.2f'%(nm,u,n,r)); n=u
print('\n'.join(reversed(out))); print('total',D.get(dst))
