"""cpert.py in out mode nets... : robustness gate (LO-17).  mode +50f: add 50 fF to VSS on each listed net (at one of its
nodes); mode x0.7: scale every C element (ground and coupling) touching the listed nets by 0.7."""
import sys,re
src,out,mode=sys.argv[1:4]; S=set(sys.argv[4:])
root=lambda n: re.sub(r'\.[tn]\d+$','',n.rstrip('#'))
L=open(src).read().splitlines(); node={}
for l in L:
    p=l.split()
    if p and p[0][0] in 'RCX':
        for t in p[1:4]:
            if root(t) in S: node.setdefault(root(t),t)
o=[];k=0
for l in L:
    p=l.split()
    if mode=='x0.7' and p and p[0][0]=='C' and len(p)>=4 and (root(p[1]) in S or root(p[2]) in S):
        v=p[3]; m={'f':1e-15,'a':1e-18,'p':1e-12}
        val=float(v[:-1])*m[v[-1]] if v[-1] in m else float(v)
        p[3]='%g'%(val*0.7); l=' '.join(p); k+=1
    o.append(l)
if mode=='+50f':
    e=max(i for i,x in enumerate(o) if x.startswith('.ends'))
    for n,t in node.items(): o.insert(e,'CPERT_%s %s VSS 50f'%(n,t)); k+=1
open(out,'w').write('\n'.join(o)+'\n'); print(mode,k,node)
