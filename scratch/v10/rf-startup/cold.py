"""RF loaded R3 + CDR cold-start diagnostic. No voltage seed on the ring."""
from pathlib import Path
import gzip, hashlib, json, re, sys
import routes

here=Path(__file__).resolve().parent
repo=here.parents[2]
analog=repo/'projects/programmable_transceiver_platform/analog'
dest=Path(sys.argv[1]).resolve()
corner=sys.argv[2]
vin,temp,lib={'tt':(3.3,27,'typical'),'ss':(3.5,32,'ss'),'ff':(3.3,22,'ff')}[corner]
dest.mkdir()
stim=here/'spi-replay.json'
samples=json.loads(stim.read_text())[0]['samples']
start=samples[5]
assert start['dist']==start['ring']==start['pfd']==start['band']==start['hf_en']==1
assert (start['mod'],start['kp'],start['g'],start['otr'],start['sel'],start['ps'],start['cs'])==(0,0,2,0,0,4,0)
t=start['last']
tx=start['tx_on']
hf=start['hf_on']
trunk=start['trunk_on']
byp=start['bypass_low']
assert trunk<byp<tx<hf<t
wires,p,info=routes.extract()
(dest/'routes.inc').write_text(wires)
sources=[repo/'scratch/v9/cross-verification/ring/new/rcx/pt_pll_ring.rc.spice']
sources.extend(here/'rcx'/('pt_'+block+'.rc.spice.gz') for block in ['cdr','prescale','clockmux','pll_vreg2'])
sources.extend(analog/'core_support/distribution/generated'/('pt_bias_'+block+'.spice') for block in ['root','bank3'])
pdk='/foss/pdks/gf180mcuD/libs.tech/ngspice'
deck=f"""* RF cold ramp, H2D begins 100ns before ring enable
.include {pdk}/design.ngspice
.lib {pdk}/sm141064.ngspice {lib}
.lib {pdk}/sm141064.ngspice res_{lib}
.lib {pdk}/sm141064.ngspice diode_{lib}
.temp {temp}
.option method=gear maxord=2 reltol=2e-3 rshunt=1e12 vntol=1e-5 abstol=1e-10
.include routes.inc
"""
ports={}
for src in sources:
    name=src.name.removesuffix('.gz')
    data=gzip.decompress(src.read_bytes()) if src.suffix=='.gz' else src.read_bytes()
    (dest/name).write_bytes(data)
    deck+=f'.include {name}\n'
    for line in data.decode().replace('\n+',' ').splitlines():
        if line.lower().startswith('.subckt '):
            part=line.split()
            ports[part[1]]=part[2:]
def inst(label,master,tokens):
    global deck
    nodes=tokens.split()
    assert len(nodes)==len(ports[master]),(master,ports[master],nodes)
    nodes=[p[x] if '.' in x else x for x in nodes]
    deck+='X'+label+' '+' '.join(nodes)+' '+master+'\n'
    info[label]=dict(zip(ports[master],nodes,strict=True))

inst('Reg','pt_pll_vreg2','vdd tx rx 0 byp byp tap gate')
inst('Root','pt_bias_root','0 root 0 0 dist 0 0 0 0 core_bias.TRK_PLL 0 0')
inst('Bank','pt_bias_bank3','vdd 0 core_bias.TRK_PLL txen core_bias.EN_pll_ring_rx core_bias.EN_cdr txbias core_bias.BIAS_pll_ring_rx core_bias.BIAS_cdr')
inst('Pll','pt_pll_ring','pll_cdr.REF pll_cdr.EN 0 0 pll_cdr.HOLD pll_cdr.IBIAS pll_cdr.PH0 pll_cdr.PH1 ph2 ph3 ph4 ph5 ph6 ph7 pll_cdr.LOCK pll_cdr.FBCK refo pll_cdr.ATB_VCTRL 0 0 0 0 0 0 0 0 0 0 0 0 0 vdd rx 0')
inst('Cdr','pt_cdr','vdd 0 cdr.IBIAS cdr.cdr_en cdr.pfd_mode 0 0 vdd 0 0 0 0 0 0 0 0 0 0 0 ibp cdr.HOLD_PLL cdr.VCTRL cdr.REF_IN 0 cdr.REF_PLL cdr.atb_cdr_pbias 0 0 0 0 0 0')
inst('Hf','pt_prescale','prescale_hf.CK_IN hfen 0 0 0 hfen prescale_hf.CK_OUT vdd 0')
inst('Mux','pt_clockmux','0 0 0 0 clockmux.H2D clockmux.WSI 0 0 clockmux.HF 0 0 txen 0 0 0 0 0 0 0 0 0 0 0 0 0 clockmux.PREF wire wsmp clockmux.CONV_CLK host vdd 0')
deck+=f"""VS vdd 0 PWL(0 0 1u 0 11u {vin})
VBY byp 0 PWL(0 0 1u 0 11u {vin} {byp}n {vin} {byp+10}n 0)
IDAC vdd root PWL(0 0 11u 0 12u 10u)
VDIST dist 0 PWL(0 0 {trunk}n 0 {trunk+1}n {vin})
VTX txen 0 PWL(0 0 {tx}n 0 {tx+1}n {vin})
VLOAD load 0 PWL(0 0 {tx}n 0 {tx+1000}n 1)
BTX tx 0 I=(50e-6+7e-3*v(load))*0.5*(1+tanh((v(tx)-0.35)/0.08))
Rtxbias txbias 0 100k
Ctxbias txbias 0 0.641443p
VHF hfen 0 PWL(0 0 {hf}n 0 {hf+1}n {vin})
VRX ens 0 PWL(0 0 {t}n 0 {t+0.1}n {vin})
REN ens {p['digital.c_cdr_en']} 100
RENR ens {p['digital.c_pll_cdr_en']} 100
RPFD ens {p['digital.c_cdr_pfd_mode']} 100
VH2D ref 0 pulse(0 {vin} {t-100}n 200p 200p 12.3n 25n)
RH2D ref {p['io_bidir_34.Y']} 100
Vstep step 0 pulse(0 1 {t-1}n 4p 4p 4p 16p)
Rstep step 0 1g
"""
observe=['vdd','tx','rx','byp','dist','root','txen','hfen','ens','core_bias.TRK_PLL','core_bias.EN_cdr','core_bias.EN_pll_ring_rx','cdr.cdr_en','cdr.pfd_mode','cdr.IBIAS','pll_cdr.EN','pll_cdr.IBIAS','pll_cdr.PH0','pll_cdr.PH1','pll_cdr.FBCK','pll_cdr.LOCK','pll_cdr.REF','pll_cdr.HOLD','pll_cdr.ATB_VCTRL','clockmux.H2D','cdr.REF_IN','prescale_hf.CK_IN','clockmux.HF']
vec=' '.join(f'v({p.get(n,n)})' for n in observe)
deck+=f""".save {vec}
.control
set num_threads=1
set wr_singlescale
set numdgt=13
tran 500n {t+320}n 0 2u
wrdata tran.txt {vec}
quit
.endc
.end
"""
(dest/'tb.cir').write_text(deck)
info.update(image=json.loads((here/'rcx/pll_vreg2.json').read_text())['report']['image'].split()[0],
    columns=observe,enable_ns=t,corner=corner,
    hashes={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in [Path(__file__),here/'routes.py',stim,*sorted(dest.iterdir())]})
(dest/'inputs.json').write_text(json.dumps(info,indent=2)+'\n')
