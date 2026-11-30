"""gadd.py in out : gate nets Magic leaves unresisted (no S/D or port driver, '#' names) get a hand gate-poly R per
device: 7.3 ohm/sq x (W/2)/L (the extractor's own centroid convention for one-end contacted nf=1 gates)."""
import sys,re
src,out=sys.argv[1:3]; L=open(src).read().splitlines(); o=[]; k=0
for l in L:
    p=l.split()
    if p and p[0][0]=='X' and ('nfet' in l or 'pfet' in l) and p[2].endswith('#'):
        w=float(re.search(r' w=([0-9.]+)u',l).group(1)); ln=float(re.search(r' l=([0-9.]+)u',l).group(1))
        r=7.3*(w/2)/ln; g=p[2][:-1]+'.hg%d'%k; k+=1
        o.append('RHG%d %s %s %.1f'%(k,p[2],g,r)); p[2]=g; l=' '.join(p)
    o.append(l)
open(out,'w').write('\n'.join(o)+'\n'); print('gate R added',k)
