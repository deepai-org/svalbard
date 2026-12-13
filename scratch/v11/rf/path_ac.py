"""Small-signal R3 path test on the published baseband filter."""
from pathlib import Path
import json,sys
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'v10/rf-signal'))
import tap

def build(dest,ch,source):
    assert source in ['dac','mix']
    tap.build(dest,ch,'tap')
    p=ch.upper()
    deck=dest/'tb.cir'
    text=deck.read_text().split('\n',1)[1]
    def change(old,new):
        nonlocal text
        assert text.count(old)==1,old
        text=text.replace(old,new)
    for pin in ('dir_tx','rx_direct'):
        change(f'c_bbfilter_{pin} VSS 0\n',f'c_bbfilter_{pin} VSS 3.3\n')
    if source=='dac':
        for leg,phase in [('P',0),('N',180)]:
            old=f'Vrx{leg} BB{p}_RX_{leg}_rcv VSS 1.65'
            new=f'Vdac{p}{leg} DAC{p}_{leg} VSS 1.65'
            ac=f' AC 0.5 {phase}'
            change(old+ac+'\n',old+'\n')
            change(new+'\n',new+ac+'\n')
    change('wrdata tran.txt core outgain',f'let txgain=mag(v(BB{p}_TX_P)-v(BB{p}_TX_N))\nwrdata tran.txt core outgain txgain')
    deck.write_text(f'* R3 TX + RX_DIRECT at 1V differential AC on {source}, {ch}\n'+text)
    f=dest/'inputs.json'
    meta=json.loads(f.read_text())
    meta['stimulus']=source
    for item in [deck,Path(__file__)]:
        meta['sha'][item.name]=tap.sha(item)
    f.write_text(json.dumps(meta,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),*sys.argv[2:])
