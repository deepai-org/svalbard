import re,collections,json,sys
f=sys.argv[1]; root=lambda n: re.sub(r'\.[tn]\d+$','',n)
models=collections.defaultdict(set); rnets=set()
for l in open(f):
    p=l.split()
    if not p: continue
    if p[0][0]=='R': rnets.add(root(p[1]))
    if p[0][0]=='X':
        i=next(j for j,x in enumerate(p) if '=' in x); m=p[i-1]
        for n in p[1:i-1]: models[root(n)].add(m)
sig=[n for n in rnets if n not in ('VDD','VSS')]
cmos=[n for n in sig if 'pfet_03v3' in models[n]]
cml=[n for n in sig if n not in cmos]
json.dump(dict(cmos=sorted(cmos),cml=sorted(cml)),open('classes.json','w'),indent=0)
print(len(sig),len(cmos),len(cml))
