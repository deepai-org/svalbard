"""R3 regulator cold-start load sensitivity at actual SPI event times."""
import gzip, hashlib, json, sys
from pathlib import Path

here=Path(__file__).resolve().parent
dest=Path(sys.argv[1]).resolve()
corner=sys.argv[2]
vin,temp,lib={'tt':(3.3,27,'typical'),'ss':(3.5,32,'ss'),'ff':(3.3,22,'ff')}[corner]
dest.mkdir()
stim=here/'spi-replay.json'
samples=json.loads(stim.read_text())[0]['samples']
start,off,restart=samples[5:8]
assert start['dist']==start['ring']==1 and off['ring']==0 and restart['ring']==1
tx=start['tx_on']
byp=start['bypass_low']
t=start['last']
r=restart['last']
d=r-restart['off_ns']
assert byp<tx<t<d<r
model=here/'rcx/pt_pll_vreg2.rc.spice.gz'
spice=gzip.decompress(model.read_bytes())
assert hashlib.sha256(spice).hexdigest()==json.loads((here/'rcx/pll_vreg2.json').read_text())['sha256']
(dest/model.stem).write_bytes(spice)
pdk='/foss/pdks/gf180mcuD/libs.tech/ngspice'
vec='v(vdd) v(tx) v(rx) v(byp) v(txen) v(rxen) i(vs)'
deck=f"""* RF r3 7mA step sensitivity, absolute SPI simulation times in ns
.include {pdk}/design.ngspice
.lib {pdk}/sm141064.ngspice {lib}
.lib {pdk}/sm141064.ngspice res_{lib}
.lib {pdk}/sm141064.ngspice diode_{lib}
.temp {temp}
.option method=gear reltol=1e-3 rshunt=1e12 abstol=1e-10 vntol=1e-5
.include {model.stem}
XDUT vdd tx rx 0 byp byp tap gate pt_pll_vreg2
VS vdd 0 PWL(0 0 1u 0 11u {vin})
VBY byp 0 PWL(0 0 1u 0 11u {vin} {byp}n {vin} {byp+10}n 0)
VTX txen 0 PWL(0 0 {tx}n 0 {tx+1000}n 1)
VRX rxen 0 PWL(0 0 {t}n 0 {t+100}n 1 {d}n 1 {d+100}n 0 {r}n 0 {r+100}n 1)
BTX tx 0 I=(50e-6+7e-3*v(txen))*0.5*(1+tanh((v(tx)-0.35)/0.08))
BRX rx 0 I=(50e-6+7e-3*v(rxen))*0.5*(1+tanh((v(rx)-0.35)/0.08))
.save {vec}
.control
set num_threads=1
set wr_singlescale
set numdgt=13
tran 500n {r+25000}n 0 2u
wrdata tran.txt {vec}
quit
.endc
.end
"""
tb=dest/'tb.cir'
tb.write_text(deck)
info=dict(image=json.loads((here/'rcx/pll_vreg2.json').read_text())['report']['image'].split()[0],
          corner=corner,events_ns=dict(bypass=byp,tx=tx,start=t,off=d,restart=r),
          hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (stim,model,tb,Path(__file__))})
(dest/'inputs.json').write_text(json.dumps(info,indent=2)+'\n')
