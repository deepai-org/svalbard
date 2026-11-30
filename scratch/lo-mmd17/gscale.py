"""gscale.py in out factor : divide R of resistors touching a wide (>=8u) MOS gate t-node by factor (models finger split)."""
import sys,re
src,out,fac=sys.argv[1],sys.argv[2],float(sys.argv[3])
L=open(src).read().splitlines(); g=set()
for l in L:
    p=l.split()
    if p and p[0][0]=='X' and ('nfet' in l or 'pfet' in l):
        w=float(next(x for x in p if x.startswith('w='))[2:-1])
        if w>=8: g.add(p[2])
n=0
for i,l in enumerate(L):
    p=l.split()
    if p and p[0][0]=='R' and len(p)>=4 and (p[1] in g or p[2] in g):
        p[3]='%g'%(float(p[3])/fac); L[i]=' '.join(p); n+=1
open(out,'w').write('\n'.join(L)+'\n'); print('scaled',n,'of gates',len(g))
