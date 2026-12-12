"""A/B the archived 1.65 V clamps against a disabled, extracted BB tap."""
from pathlib import Path
import hashlib,json,re,gzip,sys
here=Path(__file__).resolve().parent
repo=here.parents[2]
old=repo/'scratch/v9/cross-verification/rf-spacing-adc'
gen=repo/'projects/programmable_transceiver_platform/analog/rf_rx/generated'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build(out,ch,mode):
    assert ch in ['i','q'] and mode in ['clamp','tap','both']
    out.mkdir()
    p=ch.upper()
    prior=old/'distributed/matched-max'
    hashes={Path(path).name:h for h,path in [line.split() for line in (prior/'inputs.sha256').read_text().splitlines()]}
    for name in ('filter-control.spice','filter-adc-instances.spice'):
        assert sha(here/name)==hashes[name]
    saved=prior/'contact.spice'
    assert sha(saved)==hashes['contact.spice']
    stem=f'BB{p}'
    controls=(here/'filter-control.spice').read_text()
    controls='\n'.join(s for s in controls.splitlines() if not s.startswith('Ifbias_'+('q' if ch=='i' else 'i')))
    assert 'c_bbfilter_inj VSS 0' in controls and 'c_bbfilter_rx_direct VSS 0' in controls
    inst,=[s for s in (here/'filter-adc-instances.spice').read_text().splitlines() if s.startswith('Xbbfilter_'+ch+' ')]
    assert inst.split()[5:7]==[stem+'_INJ_P',stem+'_INJ_N']
    files=[gen/('bbfilter_'+ch+'.ext.spice'),gen/'bb_tap.ext.spice']
    for f in files:(out/f.name).write_bytes(f.read_bytes())
    assert 'XXX1 inj_p inj_n ' in files[0].read_text()
    raw=gzip.decompress((repo/'scratch/v9/rf-tx/tx-spacing-eco/top_max.spef.gz').read_bytes()).decode()
    pdk='/foss/pdks/gf180mcuD/libs.tech/ngspice'
    deck=f"""* 1 V differential AC test at the RX input, {ch} {mode}
.include {pdk}/design.ngspice
.lib {pdk}/sm141064.ngspice typical
.lib {pdk}/sm141064.ngspice res_typical
.lib {pdk}/sm141064.ngspice diode_typical
.lib {pdk}/sm141064.ngspice mimcap_typical
.temp 27
.option rshunt=1e11 gmin=1e-10
.include {files[0].name}
.include bb_tap.ext.spice
VSS VSS 0 0
VDD RAIL_rf_rx VSS 3.3
{controls}
{inst}
"""
    if mode!='clamp':
        deck+=f'Xtap {stem}_OBS_P {stem}_OBS_N padp padn {stem}_INJ_P {stem}_INJ_N tib VSS VSS VSS tnb RAIL_rf_rx VSS pt_bb_tap\n'
    for leg,phase in [('P',0),('N',180)]:
        node=stem+'_INJ_'+leg
        id,=re.findall(r'^(\*\d+) '+node+'$',raw,re.M)
        cap=raw.split('*D_NET '+id+' ')[1].split()[0]
        deck+=f'Vrx{leg} {stem}_RX_{leg}_rcv VSS 1.65 AC 0.5 {phase}\n'
        deck+=f'Cout{leg} ADC{p}_{leg}_drv VSS 1p\n'
        if mode!='clamp':deck+=f'Cinj{leg} {node} VSS {cap}p\n'
        for kind in ('dac','inj'):
            line,=[s for s in saved.read_text().splitlines() if s.startswith('V'+kind+p+leg+' ')]
            if kind=='inj':
                assert line.split()[1:]==[node,'VSS','1.65']
                if mode=='tap':continue
            deck+=line+'\n'
    deck+=f""".control
set wr_singlescale
set numdgt=12
ac lin 5 1meg 9meg
let core=mag(v({stem}_INJ_P)-v({stem}_INJ_N))
let outgain=mag(v(ADC{p}_P_drv)-v(ADC{p}_N_drv))
wrdata tran.txt core outgain
quit
.endc
.end
"""
    (out/'tb.cir').write_text(deck)
    meta=dict(image=json.loads((here.parent/'rf-startup/rcx/cdr.json').read_text())['report']['image'].split()[0],channel=ch,mode=mode,
              sha={f.name:sha(f) for f in [*files,saved,out/'tb.cir',Path(__file__)]})
    (out/'inputs.json').write_text(json.dumps(meta,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),*sys.argv[2:])
