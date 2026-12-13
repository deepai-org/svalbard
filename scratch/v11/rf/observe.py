"""RF PH1 through predivider, clock observation mux, isolation and debug pad."""
import gzip,hashlib,io,json,re,sys
from pathlib import Path
import numpy as np
from supply import refinger,source,project,startup
sys.path.insert(0,str(startup))
import routes
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build(dest,src,trace=None):
    assert src in (8,14)
    side='cdr' if src==14 else 'pll'
    master='pll_cdr' if src==14 else 'pll_tx'
    net='CDRPH[1]' if src==14 else 'TXPH[1]'
    routes.nets=[net,'OBS4_'+side,'CLK_OBS_DBG','clk_obs']
    wire,p,meta=routes.extract()
    top=project/'integration/chips/rf/generated/pt_analog_top.spice'
    lines=top.read_text().splitlines()
    assert f'Xobs_pre4_{side} {net} c_obs_pre4_en[{5 if src==14 else 4}] OBS4_{side} RAIL_debug VSS pt_obs_pre4' in lines
    assert next(l for l in lines if l.startswith('Xclk_obs ')).split()[1+src]=='OBS4_'+side
    assert 'Xiso_clk_obs CLK_OBS_DBG island_off[5] clk_obs VDD VSS iso_clamp_x4' in lines
    timing=project/'analog/timing/generated'
    iso=project/'analog/island_support/generated/iso-family'
    files=[timing/(m+'.ext.spice') for m in ('clk_obs16','obs_pre4')]+[iso/(m+'.pex.spice') for m in ('iso_pd','iso_clamp_x4')]
    data=''
    for i,f in enumerate(files):
        data+=re.sub(r'\bp_([np]fet_)',fr'm{i}_\1',f.read_text())+'\n'
    io_text=re.sub(r'\n\+\s*',' ',source.read_text())
    text=re.search(r'^\.SUBCKT gf180mcu_fd_io__bi_24t .*?^\.ENDS',io_text,re.M|re.S).group(0)
    text=re.sub(r'm=(\S+) w=(\S+) l=(\S+) nf=(\S+)',refinger,text)
    data+=re.sub(r' (as|ad|ps|pd|nrd|nrs|sa|sb|sd)=\S+','',text)+'\n'
    dest.mkdir()
    (dest/'models.inc').write_text(data)
    (dest/'routes.inc').write_text(wire)
    pdk='/foss/pdks/gf180mcuD/libs.tech/ngspice'
    deck=f"""* RF observation src {src}
.include {pdk}/design.ngspice
.lib {pdk}/sm141064.ngspice typical
.lib {pdk}/sm141064.ngspice res_typical
.lib {pdk}/sm141064.ngspice diode_typical
.lib {pdk}/sm141064.ngspice moscap_typical
.temp 27
.option sparse method=gear reltol=1e-3 rshunt=1e12
.include models.inc
.include routes.inc
VDD vdd 0 3.3
Ven en 0 PWL(0 0 2n 0 2.2n 3.3)
"""
    drive=p[master+'.PH1']
    stop=140
    if trace is None:
        deck+=f'Vph {drive} 0 PULSE(0 2.96 10n 100p 100p 681.25p 1562.5p)\n'
        meta['drive']='ideal640'
    else:
        path=Path(trace)
        info=json.loads((path/'inputs.json').read_text())
        raw=gzip.decompress((path/'tran.txt.gz').read_bytes())
        digest=hashlib.sha256(raw).hexdigest()
        assert digest==json.loads((path/'metrics.json').read_text())['trace_sha256']
        z=np.loadtxt(io.BytesIO(raw),usecols=(0,info['columns'].index(master+'.PH1')+1))
        t=z[:,0]*1e9-info['enable_ns']
        assert t[0]<-10 and t[-1]>=319.999
        grid=np.arange(-10,320.001,.01)
        v=np.interp(grid,t,z[:,1])
        deck+=f'Vph {drive} 0 PWL(\n'+''.join(f'+ {u+10:.2f}n {x:.9g}\n' for u,x in zip(grid,v))+'+ )\n'
        meta['drive']=digest
        stop=335
    pins=['0']*18
    pins[src]=p[f'clk_obs.IN{src}']
    pins+=['vdd' if src&(1<<i) else '0' for i in range(4)]
    pre='obs_pre4_'+side
    names=[master+'.PH1',pre+'.CK',pre+'.OUT',f'clk_obs.IN{src}','clk_obs.OUT','iso_clk_obs.A','io_bidir_37.A','pad']
    vec=' '.join(f'v({p.get(n,n)})' for n in names)
    deck+=f"""Xpre {p[pre+'.CK']} en {p[pre+'.OUT']} vdd 0 pt_obs_pre4
Xobs {' '.join(pins)} 0 0 0 en {p['clk_obs.OUT']} vdd 0 pt_clk_obs16
Xpd {p['pd_clk_obs.Y']} 0 0 iso_pd_pex
Xiso {p['iso_clk_obs.A']} 0 {p['iso_clk_obs.Y']} vdd 0 iso_clamp_x4_pex
Xpad {p['io_bidir_37.A']} 0 vdd 0 0 en pad 0 0 0 vdd 0 unused gf180mcu_fd_io__bi_24t
Cpad pad 0 10p
.save {vec}
.control
set num_threads=1
set wr_singlescale
set numdgt=13
option interp
tran 10p {stop}n 0 10p
wrdata tran.txt {vec}
quit
.endc
.end
"""
    (dest/'tb.cir').write_text(deck)
    meta.update(image=json.loads((startup/'rcx/cdr.json').read_text())['report']['image'].split()[0],src=src,columns=names,stop=stop,hashes={f.name:sha(f) for f in [Path(__file__),source,top,*files,*sorted(dest.iterdir())]})
    (dest/'inputs.json').write_text(json.dumps(meta,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),int(sys.argv[2]),*sys.argv[3:])
