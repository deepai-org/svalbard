"""pterm.py in out : set the extractor's stub resistor at each ppolyf_u_1k terminal (t-node with one R) to 0.01 ohm:
removes Magic's head/contact R, which the PDK model already carries as rt1/rt2 (85.45 ohm.um / w per terminal)."""
import sys,collections
src,out=sys.argv[1:3]; L=open(src).read().splitlines()
deg=collections.Counter(); 
for l in L:
    p=l.split()
    if p and p[0][0]=='R' and len(p)>=4: deg[p[1]]+=1; deg[p[2]]+=1
tn=set()
for l in L:
    p=l.split()
    if p and p[0][0]=='X' and 'ppolyf' in l:
        for n in p[1:3]:
            if deg[n]==1: tn.add(n)
n=0; tot=0
for i,l in enumerate(L):
    p=l.split()
    if p and p[0][0]=='R' and len(p)>=4 and (p[1] in tn or p[2] in tn):
        tot+=float(p[3]); p[3]='0.01'; L[i]=' '.join(p); n+=1
open(out,'w').write('\n'.join(L)+'\n'); print('stubs',n,'removed ohm total %.0f'%tot)
