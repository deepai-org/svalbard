"""Cross-check the analog source selections against archived digital samples."""
from pathlib import Path
import json
here=Path(__file__).resolve().parent
base=here.parent/'rf-startup'
old=here.parents[1]/'v9/cross-verification/rf-spacing-adc'
spi=json.loads((base/'spi-board.json').read_text())[0]
for mode,levels in [('cml',[1,1,1]),('passive',[1,0,0])]:
    trace=json.loads((base/('receiver-'+mode+'.json')).read_text())[0]
    assert trace['chip']=='rf'
    samples=trace['samples']
    for s,ref in zip(samples[:9],spi['samples'],strict=True):
        assert {k:s[k] for k in ref}==ref
    assert [s['step'] for s in samples[9:]]==['injection','isolated tap','RX']
    for s,inj,rx in zip(samples[9:],[1,0,0],[0,0,1],strict=True):
        assert s['rxmix_i_en']==s['rxmix_q_en']==rx
        assert s['bbfilter_inj']==s['bb_tap_inj_en']==inj
        assert [s[k] for k in ['lo_ext','lo_int','lo_cmlsel']]==levels
        assert s['qvco_en']==0 and s['adc_ilen']==s['adc_i_en']==s['adc_q_en']==1
        assert s['cs']==8 and s['hf']==s['hf_en']==s['ring']==s['dist']==1
    writes=[command for command,response in trace['commands'] if command.startswith('X 128 132 ')]
    assert writes==['X 128 132 '+str(3 if mode=='cml' else 1)]
    print(mode,levels,'verified')
for case in ['contact','distributed/min','distributed/max','distributed/matched-min','distributed/matched-max']:
    lines=(old/case/'contact.spice').read_text().splitlines()
    assert [line for line in lines if line.startswith(('VEXT ','VINT ','VCSL '))]==['VEXT ext 0 3.3','VINT int 0 0','VCSL cmlsel 0 0']
    assert len([l for l in lines if l.startswith('Vinj') and l.endswith(' VSS 1.65')])==4
print('Five archived passive cases checked')
