"""Connected RF chain with a shared 40 kohm VCM source. Diagnostic clock only."""
import sys,json
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'v10/rf-signal'))
import receive
def build(dest,stim,case):
    assert case in ('pilot','screen','settled')
    receive.build(dest,'cml',stim,'settled' if case=='settled' else 'screen')
    meta=json.loads((dest/'inputs.json').read_text())
    deck=dest/'tb.cir'
    control=dest/'adc-control.spice'
    old='Vcm VCM_MASTER VSS 1.65'
    assert control.read_text().count(old)==1
    control.write_text(control.read_text().replace(old,'Vcm vm_src VSS 1.65\nRshared vm_src VCM_MASTER 40k'))
    s=deck.read_text()
    if case=='pilot':
        assert 'tran 8p 895n 0n 8p' in s
        s=s.replace('tran 8p 895n 0n 8p','tran 8p 4n 0n 8p')
    meta['analog_nodes'].append('VCM_MASTER')
    deck.write_text(''.join(l.rstrip()+' v(VCM_MASTER)\n' if l.startswith(('.save ','wrdata analog.txt ')) else l for l in s.splitlines(True)))
    meta.update(case=case,adc_clock='diagnostic 40 MHz',VCM_ohm=40000)
    for item in (deck,control,Path(__file__)):
        meta['hashes'][item.name]=receive.digest(item.read_bytes())
    (dest/'inputs.json').write_text(json.dumps(meta,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),*sys.argv[2:])
