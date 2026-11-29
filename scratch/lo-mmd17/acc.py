"""acc.py in out cpf rk : replace the K0 source followers (nfet w=30u, drain VDD) and their w=64u tails by AC coupling:
C (cpf pF) from the prescaler output to the old K0 node, R (rk kohm) from K0 to VCB (net of the 47u/53u bias poly)."""
import sys,re
src,out,cp,rk=sys.argv[1],sys.argv[2],float(sys.argv[3]),float(sys.argv[4])
root=lambda n: re.sub(r'\.[tn]\d+$','',n)
L=open(src).read().splitlines(); fol=[]; vcb=None
for l in L:
    p=l.split()
    if p and p[0][0]=='X' and ' w=30u ' in l and root(p[1])=='VDD': fol.append((p[0],p[2],p[3]))
    if p and p[0][0]=='X' and 'ppolyf' in l and 'r_length=47u' in l: vcb=p[1]
K={root(s) for _,_,s in fol}; drop={x for x,_,_ in fol}
o=[]
for l in L:
    p=l.split()
    if p and p[0][0]=='X' and (p[0] in drop or (' w=64u ' in l and root(p[1]) in K)): continue
    o.append(l)
e=max(i for i,x in enumerate(o) if x.startswith('.ends'))
for k,(x,g,s) in enumerate(fol):
    o.insert(e,'CACC%d %s %s %gp'%(k,g,s,cp)); o.insert(e,'RACC%d %s %s %gk'%(k,s,vcb,rk))
open(out,'w').write('\n'.join(o)+'\n'); print(fol,vcb)
