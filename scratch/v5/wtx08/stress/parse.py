import re,sys,glob
LIM={'03v3':3.63,'06v0':6.6}
for f in sorted(glob.glob('*.show')):
    toks=open(f).read().split()
    # walk blocks
    i=0; devs=[]
    while i<len(toks):
        if toks[i]=='device':
            j=i+1; names=[]
            while toks[j]!='model': names.append(toks[j]); j+=1
            n=len(names); mods=toks[j+1:j+1+n]; j+=1+n
            vals={}
            for k in ('vgs','vds','vbs'):
                assert toks[j]==k; vals[k]=[float(x) for x in toks[j+1:j+1+n]]; j+=1+n
            for q in range(n): devs.append((names[q],mods[q],vals['vgs'][q],vals['vds'][q],vals['vbs'][q]))
            i=j
        else: i+=1
    worst={}
    for nm,m,vgs,vds,vbs in devs:
        cl='03v3' if '03v3' in m else '06v0'
        vgd=vgs-vds; vbd=vbs-vds
        for k,v in (('vgs',vgs),('vds',vds),('vgd',vgd),('vbs',vbs),('vbd',vbd)):
            key=(cl,k)
            if key not in worst or abs(v)>abs(worst[key][0]): worst[key]=(v,nm)
    out=[f"{c}.{k}={worst[(c,k)][0]:+.2f}" for c in ('03v3','06v0') for k in ('vgs','vds','vgd','vbd') if (c,k) in worst]
    bad=[f"{c}.{k}" for (c,k),(v,n) in worst.items() if abs(v)>LIM[c] and k!='vbs']
    print(f, len(devs), ' '.join(out), 'VIOL' if bad else 'ok', bad)
