"""c2c.py in out k : the CML->CMOS converter (pfet w=6u pair) gets k extra parallel copies of its pfets, input pair and tail."""
import sys,re
src,out,k=sys.argv[1],sys.argv[2],int(sys.argv[3]); root=lambda n: re.sub(r'\.[tn]\d+$','',n)
L=open(src).read().splitlines(); X=lambda l: l.split()
P=[l for l in L if l.startswith('X') and 'pfet_03v3' in l and ' w=6u ' in l]
XZ={root(X(l)[1]) for l in P}
A=[l for l in L if l.startswith('X') and 'nfet_03v3' in l and ' w=10u ' in l and root(X(l)[1]) in XZ]
T={root(X(l)[3]) for l in A}
Tl=[l for l in L if l.startswith('X') and 'nfet_03v3' in l and ' w=32u ' in l and root(X(l)[1]) in T]
dup=P+A+Tl; e=max(i for i,x in enumerate(L) if x.startswith('.ends'))
for l in dup:
    for i in range(k): p=X(l); p[0]+='c%d'%i; L.insert(e,' '.join(p))
open(out,'w').write('\n'.join(L)+'\n'); print(len(P),len(A),len(Tl))
