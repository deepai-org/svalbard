"""ckt.py in out tail_extra rwidth : add tail_extra copies of one prescaler tail per latch (w=40u, gate NB) and set the 4
prescaler load ppolyf widths (r_width=5u) to rwidth. Screens a prescaler current change on an extracted netlist."""
import sys
src,out,k,rw=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4]
L=open(src).read().splitlines(); o=[]; seen=set(); n=0
for l in L:
    p=l.split()
    if p and p[0][0]=='X' and ' w=40u ' in l and 'nfet' in l and p[1].split('.')[0] not in seen:
        seen.add(p[1].split('.')[0])
        for i in range(k): q=p[:]; q[0]=p[0]+'x%d'%i; o.append(' '.join(q)); n+=1
    if 'ppolyf_u_1k' in l and 'r_width=5u' in l: l=l.replace('r_width=5u','r_width='+rw); n+=100
    o.append(l)
open(out,'w').write('\n'.join(o)+'\n'); print(n)
