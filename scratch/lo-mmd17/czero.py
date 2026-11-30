"""czero.py in out nets.json key : delete C elements (ground and coupling) touching any net of the set."""
import sys,json,re
src,out,js,key=sys.argv[1:5]; S=set(json.load(open(js))[key]) if key!='all' else None
root=lambda n: re.sub(r'\.[tn]\d+$','',n.rstrip('#'))
o=[];n=0
for l in open(src).read().splitlines():
    p=l.split()
    if p and p[0][0]=='C' and len(p)>=4 and (S is None or root(p[1]) in S or root(p[2]) in S): n+=1; continue
    o.append(l)
open(out,'w').write('\n'.join(o)+'\n'); print('removed C',n)
