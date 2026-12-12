"""Test signed I/Q capture directly at both ADC inputs before the mixer trial."""
import hashlib,json,sys
from pathlib import Path
here=Path(__file__).resolve().parent
repo=here.parents[2]
dest=Path(sys.argv[1]).resolve()
mode=sys.argv[2]
sense={'plus':1,'minus':-1,'mute':0}[mode]
dest.mkdir()
pdk='/foss/pdks/gf180mcuD/libs.tech/ngspice'
deck=f"""* Direct ADC diagnostic. 40 MS/s, 5 MHz, I cos, Q sin, 0.4 V differential peak
.include {pdk}/design.ngspice
.lib {pdk}/sm141064.ngspice typical
.lib {pdk}/sm141064.ngspice res_typical
.lib {pdk}/sm141064.ngspice diode_typical
.lib {pdk}/sm141064.ngspice mimcap_typical
.temp 27
.option klu method=gear reltol=1e-3 rshunt=1e11 gmin=1e-10
VDD vdd 0 3.3
VCM cm 0 1.65
VREF ref 0 1
VEN en 0 PWL(0 0 10n 0 10.2n 3.3)
VCLK clk 0 PULSE(0 3.3 40n .3n .3n 12.2n 25n)
.model clamp d is=1e-14
"""
vec=['clk','en','cm','ref']
digest=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
meta=dict(mode=mode,sense=sense,models={},image=json.loads((here.parent/'rf-startup/rcx/cdr.json').read_text())['report']['image'].split()[0])
for ch in 'iq':
    block='adc_'+ch
    cell=json.loads((here.parent/'rf-startup/filled.json').read_text())['cells'][block]
    gds=repo/cell['gds']
    assert digest(gds)==cell['sha']
    src=gds.with_suffix('.ext.spice')
    (dest/src.name).write_bytes(src.read_bytes())
    meta['models'][block]=dict(gds=cell['sha'],spice=digest(src))
    ports,=[line.split()[2:] for line in src.read_text().replace('\n+',' ').splitlines() if line.lower().startswith('.subckt pt_adc_')]
    assert ports[:14]=='VDD VSS INP INN VCM VREF IBIAS CLK ACQ0 ACQ1 EN ILEN TEST0 TEST1'.split()
    signals=[ch+'_'+n.lower() for n in ports[14:]]
    phase=90 if ch=='i' else 0
    amp=.2*(abs(sense) if ch=='i' else sense)
    deck+=f""".include {src.name}
I{ch} vdd {ch}bias 10u
D{ch} {ch}bias vdd clamp
V{ch}p {ch}p 0 SIN(1.65 {amp} 5meg 0 0 {phase})
V{ch}n {ch}n 0 SIN(1.65 {-amp} 5meg 0 0 {phase})
X{ch} vdd 0 {ch}p {ch}n cm ref {ch}bias clk 0 0 en vdd 0 0 {' '.join(signals)} pt_{block}
"""
    vec.extend([ch+'p',ch+'n','x'+ch+'.sample_a','x'+ch+'.sample_b',*signals])
# Preserve exact solver samples of conversion controls and signed words.
v=' '.join('v('+name+')' for name in vec)
deck+=f""".save {v}
.control
set num_threads=1
set wr_singlescale
tran 50p 895n 0 50p
wrdata tran.txt {v}
quit
.endc
.end
"""
tb=dest/'tb.cir'
tb.write_text(deck)
meta.update(columns=vec,deck=digest(tb),generator=digest(Path(__file__)))
(dest/'inputs.json').write_text(json.dumps(meta,indent=2)+'\n')
