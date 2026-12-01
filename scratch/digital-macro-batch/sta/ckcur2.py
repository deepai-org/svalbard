import csv, collections, math, json
exec(open('ckcur.py').read().split("out={}")[0])
HOST={'hcore','egress_mem','hddr','hword','hsdr','h2d','h2d_cap','d2h_oddr','d2h_osel'}
def wave_host(s, gate=(), spread=None, W=12.8):
    nb=int(round(W/BIN)); w=[0.0]*nb
    for n,arr in s.items():
        if n not in HOST or n in gate: continue
        T=PER[n]; ref=min(s['hddr'])
        for i,a in enumerate(arr):
            t0=(a-ref)
            if spread and n in ('hcore','egress_mem'): t0+=spread*((i%11)/10.0-0.5)
            k=0.0
            while k<W:
                t=(t0+k)%W; w[int(t/BIN)%nb]+=1.0
                for j in range(10): w[int(((t+0.45+j*0.1)%W)/BIN)%nb]+=QD/10
                k+=T
    return w
def h(w,f,W=12.8):
    n=len(w); re_=sum(v*math.cos(2*math.pi*f*1e-3*i*BIN) for i,v in enumerate(w)); im=sum(v*math.sin(2*math.pi*f*1e-3*i*BIN) for i,v in enumerate(w))
    return 2*math.hypot(re_,im)/n
res={}
for chip in ['rf','wired']:
    s=load(f'ck_{chip}_r1.csv')
    tot_async={n:len(s[n]) for n in s if n in PER and n not in HOST}
    print(f'== {chip}: host-family sinks', {n:len(s[n]) for n in s if n in HOST}, '| async sinks', tot_async)
    cases=[('baseline',{}),('(a) egress array clock gated when not written',dict(gate=('egress_mem',))),
           ('(b) hcore+array skew spread 1 ns',dict(spread=1.0)),('(b) spread 2 ns',dict(spread=2.0))]
    for name,kw in cases:
        w=wave_host(s,**kw); q=sum(w)
        r=dict(peak_per_0p1ns=max(w),charge_per_12p8ns=q,h78=h(w,78.125),h156=h(w,156.25),bin_ns=BIN,window_ns=12.8,charge_per_bin=[round(x,3) for x in w])
        res[f'{chip}:{name}']=r
        print(f'  {name:48s} peak {max(w):7.1f}  charge/12.8ns {q:7.0f}  |78.1| {r["h78"]:6.1f}  |156| {r["h156"]:6.1f}')
json.dump(dict(model=open('ckcur.py').read().split('import')[0],cases=res),open('clock_charge_waveforms.json','w'))
