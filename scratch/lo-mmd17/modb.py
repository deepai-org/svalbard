"""modb.py in out k : nets that drive CML 6u gates from a minimum CMOS inverter (pfet 2u + nfet 1u drains) get k extra
copies of that inverter (MOD1B, P0/P0B, P1/P1B): models upsizing XM1I (and the program-bit inverters) to inv(1+k)."""
import sys,re,collections
src,out,k=sys.argv[1],sys.argv[2],int(sys.argv[3]); root=lambda n: re.sub(r'\.[tn]\d+$','',n)
L=open(src).read().splitlines(); D=collections.defaultdict(list)
for l in L:
    p=l.split()
    if p and p[0][0]=='X' and ('nfet' in l or 'pfet' in l):
        w=re.search(r' w=(\S+)u',l).group(1); m='p' if 'pfet' in l else 'n'
        D[root(p[2])].append(('g',m,w,l)); D[root(p[1])].append(('d',m,w,l))
nets=[n for n,v in D.items() if any(t=='g' and m=='n' and w=='6' for t,m,w,_ in v)
      and any(t=='d' and m=='p' and w=='2' for t,m,w,_ in v) and any(t=='d' and m=='n' and w=='1' for t,m,w,_ in v)]
dup=[l for n in nets for t,m,w,l in D[n] if t=='d' and ((m=='p' and w=='2') or (m=='n' and w=='1'))]
e=max(i for i,x in enumerate(L) if x.startswith('.ends'))
for l in dup:
    for i in range(k): p=l.split(); p[0]+='m%d'%i; L.insert(e,' '.join(p))
open(out,'w').write('\n'.join(L)+'\n'); print(nets,len(dup))
