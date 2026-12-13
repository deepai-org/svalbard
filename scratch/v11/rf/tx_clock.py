"""TX ring alternate clock diagnostic, TT, command times after TX enable compressed."""
import gzip,hashlib,json,sys
from pathlib import Path
here=Path(__file__).resolve().parent
start=here.parents[1]/'v10/rf-startup'
analog=here.parents[2]/'projects/programmable_transceiver_platform/analog'
sys.path.insert(0,str(start))
import routes
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def build(dest,spi,div):
    obs=json.loads(spi.read_text())[0]['samples']
    tx=next(o for o in obs if o['step']=='tx')
    last=obs[-1]
    assert last['step']=='RX' and last['lo_ext']==last['lo_cmlsel']==last['ready']==last['tx']==1
    assert (last['ps'],last['clockmux_ws'],last['cs'],last['prescale_conv_d'],last['pll_tx_n4'],last['pll_tx_n8'],last['pll_tx_band'])==(4,1,1,div//2,int(div==4),0,1)
    t=tx['tx_on']; by=tx['bypass_low']; tr=tx['trunk_on']
    assert tr<by<t
    dest.mkdir()
    routes.nets='TXPH[0] TXPH[1] PLL_TX_LOCK PLL_TX_FBCK ATBN_pll_vctrl c_pll_tx_en BIAS_pll_ring_tx PREF WIRE_CK PRE_CONV_CK CONV_CLK CONV_CLK_C h2d_clk ATBN_pll_ibias'.split()
    wire,p,meta=routes.extract()
    (dest/'routes.inc').write_text(wire)
    core=analog/'timing/generated/pll_ring_core.rc.spice'
    assert sha(core.with_name('pll_ring_core.gds'))==next(x['sha'] for x in json.loads((start/'filled.json').read_text())['cells'].values() if x['cell']=='pt_pll_ring_core')
    srcs=[core,analog/'island_support/generated/iso-family/iso_clamp_x4.pex.spice']
    srcs.extend(start/'rcx'/('pt_'+s+'.rc.spice.gz') for s in ('prescale','clockmux'))
    srcs.extend(analog/'core_support/distribution/generated'/('pt_bias_'+s+'.spice') for s in ('root','bank3'))
    pdk='/foss/pdks/gf180mcuD/libs.tech/ngspice'
    deck=f"""* RF TX clock TT diagnostic
.include {pdk}/design.ngspice
.lib {pdk}/sm141064.ngspice typical
.lib {pdk}/sm141064.ngspice res_typical
.lib {pdk}/sm141064.ngspice diode_typical
.temp 27
.option sparse method=gear maxord=2 reltol=2e-3 rshunt=1e12 vntol=1e-5 abstol=1e-10
.include routes.inc
"""
    ports={}
    for src in srcs:
        name=src.name.removesuffix('.gz')
        data=gzip.decompress(src.read_bytes()) if src.suffix=='.gz' else src.read_bytes()
        (dest/name).write_bytes(data)
        deck+=f'.include {name}\n'
        for line in data.decode().replace('\n+',' ').splitlines():
            if line.lower().startswith('.subckt '):
                _,master,*pins = line.split()
                ports[master]=pins
    def inst(label,master,pins):
        nonlocal deck
        nodes=[p[n] if '.' in n else n for n in pins.split()]
        meta[label]=dict(zip(ports[master],nodes,strict=True))
        deck+='X'+label+' '+' '.join(nodes)+' '+master+'\n'
    rail=start/'evidence/board-rail-tt'
    events=json.loads((rail/'inputs.json').read_text())['events_ns']
    assert (tr,by,t)==tuple(events[k] for k in ('trunk','bypass','tx'))
    data=gzip.decompress((rail/'tran.txt.gz').read_bytes())
    meta['rail_sha']=hashlib.sha256(data).hexdigest()
    assert meta['rail_sha']==json.loads((rail/'metrics.json').read_text())['sha256']
    deck+='Vtxrail tx 0 PWL(\n'
    for row in data.decode().splitlines():
        terms=row.split()
        deck+=f'+ {terms[0]} {terms[2]}\n'
    deck+='+ )\n'
    meta['feedback']=False
    inst('Root','pt_bias_root','0 root 0 0 dist 0 0 0 0 core_bias.TRK_PLL 0 0')
    inst('Bank','pt_bias_bank3','vdd 0 core_bias.TRK_PLL core_bias.EN_pll_ring_tx 0 0 core_bias.BIAS_pll_ring_tx spare1 spare2')
    inst('Ring','pt_pll_ring_core','pll_tx.REF pll_tx.EN '+('en' if div==4 else '0')+' 0 0 pll_tx.IBIAS pll_tx.PH0 pll_tx.PH1 ph2 ph3 ph4 ph5 ph6 ph7 pll_tx.LOCK pll_tx.FBCK refo pll_tx.ATB_VCTRL vdd tx 0')
    inst('Mux','pt_clockmux','clockmux.PLLW 0 0 0 clockmux.H2D 0 clockmux.CONV_INT 0 0 0 0 en ws 0 0 0 0 0 0 cs 0 0 0 0 0 clockmux.PREF clockmux.WIRE wsmp clockmux.CONV_CLK host vdd 0')
    inst('Div','pt_prescale','prescale_conv.CK_IN ws '+('0 ws 0 0' if div==4 else '0 0 0 ws')+' prescale_conv.CK_OUT vdd 0')
    inst('Iso','iso_clamp_x4_pex','iso_conv_clk.A 0 iso_conv_clk.Y vdd 0')
    cols='vdd tx en pll_tx.EN pll_tx.REF pll_tx.IBIAS pll_tx.ATB_VCTRL pll_tx.PH0 pll_tx.PH1 pll_tx.FBCK pll_tx.LOCK ws cs clockmux.WIRE prescale_conv.CK_OUT clockmux.CONV_CLK adc_i.CLK adc_q.CLK'.split()
    vec=' '.join(f'v({p.get(n,n)})' for n in cols)
    deck+=f"""VS vdd 0 PWL(0 0 1u 0 13u 3.3)
VBY byp 0 PWL(0 0 1u 0 13u 3.3 {by}n 3.3 {by+10}n 0)
IDAC vdd root PWL(0 0 13u 0 14u 10u)
VDIST dist 0 PWL(0 0 {tr}n 0 {tr+1}n 3.3)
VEN en 0 PWL(0 0 {t}n 0 {t+0.1}n 3.3)
REN en {p['digital.c_pll_tx_en']} 100
VWS ws 0 PWL(0 0 {t+15}n 0 {t+16}n 3.3)
VCS cs 0 PWL(0 0 {t+31}n 0 {t+32}n 3.3)
VH2D ref 0 pulse(0 3.3 {t-100}n 200p 200p 12.3n 25n)
RH2D ref {p['io_bidir_34.Y']} 100
Vstep step 0 pulse(0 1 {t-1}n 10p 10p 10p 40p)
Rstep step 0 1g
.save {vec}
.control
set num_threads=1
set wr_singlescale
set numdgt=13
tran 500n {t+325}n 0 2u
wrdata tran.txt {vec}
quit
.endc
.end
"""
    (dest/'tb.cir').write_text(deck)
    meta.update(image=json.loads((start/'rcx/pll_vreg2.json').read_text())['report']['image'].split()[0],
        columns=cols,enable_ns=t,div=div,hashes={x.name:sha(x) for x in [Path(__file__),start/'routes.py',spi,*sorted(dest.iterdir())]})
    (dest/'inputs.json').write_text(json.dumps(meta,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]))
