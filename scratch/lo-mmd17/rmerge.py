"""rmerge.py in out thr : short resistors below thr ohm (union-find), port nodes kept as representatives."""
import sys
src,out,thr=sys.argv[1],sys.argv[2],float(sys.argv[3])
L=open(src).read().splitlines()
ports=set()
for l in L:
    if l.startswith('.subckt'): ports=set(l.split()[2:])
par={}
def f(x):
    while par.get(x,x)!=x: par[x]=par.get(par[x],par[x]); x=par[x]
    return x
def u(a,b):
    a,b=f(a),f(b)
    if a==b: return
    if b in ports: a,b=b,a
    par[b]=a
for l in L:
    p=l.split()
    if p and p[0][0]=='R' and len(p)>=4:
        try:
            if float(p[3])<thr: u(p[1],p[2])
        except ValueError: pass
o=[];n=0
for l in L:
    p=l.split()
    if p and p[0][0] in 'RCDX' and not l.startswith('.'):
        if p[0][0]=='R':
            try:
                if float(p[3])<thr: n+=1; continue
            except ValueError: pass
        if p[0][0]=='X': i=next((j for j,x in enumerate(p) if '=' in x),len(p)); nn=i-1
        else: nn=3
        for j in range(1,nn): p[j]=f(p[j])
        if p[0][0]=='C' and p[1]==p[2]: continue
        l=' '.join(p)
    o.append(l)
open(out,'w').write('\n'.join(o)+'\n'); print('shorted',n,'remaining R',sum(1 for x in o if x[:1]=='R'))
