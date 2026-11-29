# Vectorless, STA-timed clock-edge charge model (round-3 netlists, tt 25C 3.30 V, nom SPEF, propagated clocks).
# Each register clock sink switches q_ck at its STA clock arrival (clock pin + its share of the tree), then its Q net
# switches alpha*q_d one clk->Q (0.45 ns) later spread over 1 ns. Units: q_ck = 1 (per-sink clock charge); q_d = 1.5,
# alpha = 0.15. Waveform = charge per 0.1 ns bin over one 25.6 ns window (lcm of the host clocks), full host rate.
# The absolute scale is for the power owner to calibrate against PWR-DIG (average current); the shape, the per-edge
# charges and the 78.125 / 156.25 MHz components are the result.
import csv, collections, math, json, sys
BIN=0.1; WIN=25.6; QD=1.5*0.15
PER={'hcore':12.8,'hddr':6.4,'hword':6.4,'hsdr':6.4,'h2d':6.4,'h2d_cap':6.4,'d2h_oddr':6.4,'d2h_osel':6.4,'egress_mem':12.8,
     'wrx':16.0,'wtx':16.0,'egress_wtx':16.0,'wstb':8.0,'ingress_wrx':16.0,'ref':10.0,'rfrx':25.0,'rftx':25.0,'egress_rftx':25.0,'ingress_rfrx':25.0}
def load(f):
    s=collections.defaultdict(list)
    for name,a,cell in csv.reader(open(f)):
        n=name.split('+')[0]
        if n=='egress_mem_sclk': n='egress_mem'      # streaming: the egress array runs on hcore (memory_clock_mux)
        try: s[n].append(float(a))
        except: pass
    return s
def wave(s, gate=(), spread=None, mode='rf'):
    nb=int(WIN/BIN); w=[0.0]*nb
    hc=min(s['hcore']) if s['hcore'] else 0
    for n,arr in s.items():
        if n not in PER or n in gate: continue
        T=PER[n]; base=min(arr)
        if n=='egress_mem': base=min(s['egress_mem']); off=hc   # aligned with the hcore root
        for i,a in enumerate(arr):
            t0=(a-base)%T
            if n=='egress_mem': t0=(a-base)%T+ (hc% T)*0  # same edge as hcore (tree arrival kept)
            if spread and n in ('hcore','egress_mem'): t0+= spread*((i%11)/10.0-0.5)
            k=0.0
            while t0+k<WIN:
                t=t0+k
                w[int(t/BIN)%nb]+=1.0
                for j in range(10): w[int((t+0.45+j*0.1)/BIN)%nb]+=QD/10
                k+=T
    return w
def harm(w,f):
    re_=sum(v*math.cos(2*math.pi*f*i*BIN*1e-3*1e0) for i,v in enumerate(w)); im=sum(v*math.sin(2*math.pi*f*i*BIN*1e-3) for i,v in enumerate(w))
    return 2*math.hypot(re_,im)/len(w)
out={}
for chip in ['rf','wired']:
    s=load(f'ck_{chip}_r1.csv')
    # synchronous host family aligned to one source (host_word_clk); async domains placed at their STA arrival mod period
    cases={'baseline':wave(s),
           'gate_egress_array_idle':wave(s,gate=('egress_mem',)),
           'gate_egress_array_and_ref':wave(s,gate=('egress_mem','ref')),
           'spread_hcore_1ns':wave(s,spread=1.0),
           'spread_hcore_2ns':wave(s,spread=2.0),
           'spread_hcore_6.4ns(=two-phase)':wave(s,spread=6.4)}
    print(f'== {chip}: sinks per domain', {k:len(v) for k,v in s.items() if k in PER})
    for k,w in cases.items():
        pk=max(w); c78=harm(w,78.125); c156=harm(w,156.25); c100=harm(w,100.0)
        print(f'  {k:32s} peak/bin {pk:7.1f}  |78.1 MHz| {c78:6.2f}  |100 MHz| {c100:6.2f}  |156 MHz| {c156:6.2f}')
        out[f'{chip}:{k}']=dict(bin_ns=BIN,window_ns=WIN,charge_per_bin=[round(x,3) for x in w],peak=pk,h78=c78,h100=c100,h156=c156)
json.dump(out,open('clock_charge_waveforms.json','w'))
