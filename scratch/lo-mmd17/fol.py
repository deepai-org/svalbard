"""fol.py in out k [fw] : K0 followers (nfet w=30u, drain VDD): add k extra copies of their w=64u tail (bias x(1+k));
optional fw: also add parallel follower copies (fw = number of extra 30u followers)."""
import sys,re
src,out,k=sys.argv[1],sys.argv[2],int(sys.argv[3]); fw=int(sys.argv[4]) if len(sys.argv)>4 else 0
root=lambda n: re.sub(r'\.[tn]\d+$','',n)
L=open(src).read().splitlines(); K=set(); fl=[]
for l in L:
    p=l.split()
    if p and p[0][0]=='X' and ' w=30u ' in l and root(p[1])=='VDD': K.add(root(p[3])); fl.append(l)
o=[]; n=0
for l in L:
    p=l.split(); o.append(l)
    if p and p[0][0]=='X' and ' w=64u ' in l and root(p[1]) in K:
        for i in range(k): q=p[:]; q[0]+='t%d'%i; o.append(' '.join(q)); n+=1
e=max(i for i,x in enumerate(o) if x.startswith('.ends'))
for l in fl:
    p=l.split()
    for i in range(fw): q=p[:]; q[0]+='f%d'%i; o.insert(e,' '.join(q)); n+=1
open(out,'w').write('\n'.join(o)+'\n'); print('K0 nets',K,'added',n)
