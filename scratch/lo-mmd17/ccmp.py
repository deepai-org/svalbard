import re,collections,sys
root=lambda n: re.sub(r'\.[tn]\d+$','',n.rstrip('#'))
def load(f):
    P=collections.Counter(); G=collections.Counter()
    for l in open(f):
        p=l.split()
        if p and p[0][0]=='C' and len(p)>=4:
            v=p[3]; m={'f':1,'a':1e-3,'p':1e3}
            try: val=float(v[:-1])*m[v[-1]] if v[-1] in m else float(v)*1e15
            except: continue
            a,b=root(p[1]),root(p[2])
            if a==b: continue
            if b in ('VSS','0') or a in ('VSS','0'): G[a if b in ('VSS','0') else b]+=val
            else: P[tuple(sorted((a,b)))]+=val
    return P,G
P1,G1=load(sys.argv[1]); P2,G2=load(sys.argv[2])
d=sorted(((P2[k]-P1[k],k) for k in set(P1)|set(P2)),key=lambda x:-abs(x[0]))
for x in d[:15]: print('%7.2f fF'%x[0],x[1], '%.2f -> %.2f'%(P1[x[1]],P2[x[1]]))
