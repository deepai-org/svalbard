import sys,re,collections
from heapq import heappush,heappop
f=sys.argv[1]; port=sys.argv[2]
adj=collections.defaultdict(list); taps=[]
for l in open(f):
    p=l.split()
    if not p: continue
    if p[0][0]=='R' and len(p)>=4:
        try: r=float(p[3])
        except: continue
        adj[p[1]].append((p[2],r)); adj[p[2]].append((p[1],r))
    elif p[0][0]=='X':
        i=next(j for j,x in enumerate(p) if '=' in x); m=p[i-1]
        w=next((x for x in p if x.startswith(('w=','r_width='))),'')
        for k,n in enumerate(p[1:i-1]):
            if n.startswith(port+'.') : taps.append((n,m,w,k))
D={port:0};h=[(0,port)]
while h:
    d,u=heappop(h)
    if d>D[u]: continue
    for v,r in adj[u]:
        if d+r<D.get(v,1e18): D[v]=d+r; heappush(h,(d+r,v))
g=collections.defaultdict(list)
for n,m,w,k in taps:
    if k==3 and m.startswith('nfet'): continue  # bulk
    g[(m,w)].append(D.get(n,float('nan')))
for k,v in sorted(g.items(),key=lambda x:-max(x[1])):
    v.sort(); print('%-14s %-14s n=%3d min %6.1f med %6.1f max %6.1f'%(k[0],k[1],len(v),v[0],v[len(v)//2],v[-1]))
