"""Verify the R3 connectivity discrepancy. Success confirms a missing loopback."""
import gzip,hashlib,json,sys,tempfile,subprocess
from pathlib import Path
import numpy as np
from path_ac import build,here,tap
if not __debug__:raise RuntimeError('enable assertions')
repo=here.parents[2]
project=repo/'projects/programmable_transceiver_platform'
ev=here/'evidence'
filled=json.loads((here.parents[1]/'v10/rf-startup/filled.json').read_text())
top=project/'integration/chips/rf/generated/pt_analog_top.spice'
assert filled['stream']=='93f0647b83e34f9ae1780d938258c97acc54cbb17207694a9805a412ab5be673'

def check_circuit(ch,net,chip):
    # Trace both polarities at the top and inside the extracted switch matrix.
    def inst(name):
        x,=[l.split()[1:] for l in chip.splitlines() if l.startswith('X'+name+'_'+ch+' ')]
        return x
    f=inst('bbfilter')
    assert f[:2]==inst('rxmix')[4:6]
    assert f[2:4]==inst('dac')[2:4]
    assert f[6:8]==inst('adc')[2:4]
    assert f[8:10]==inst('txmix')[2:4]
    assert len(set(f[:10]))==10
    assert f[13:17]==['c_bbfilter_'+ch+'_en','c_bbfilter_dir_tx','c_bbfilter_inj','c_bbfilter_rx_direct']
    ctl=net.split('.subckt pt_bbf_ctl ')[1].split('.ends')[0]
    mos=[l.split()[1:5] for l in ctl.splitlines() if l.startswith('X') and ' nfet_03v3 ' in l]
    for leg in 'pn':
        drivers={(gate,b if a=='out_rx_'+leg else a) for a,gate,b,bulk in mos if 'out_rx_'+leg in (a,b)}
        assert drivers=={('k_rxd','rx_in_'+leg),('k_orx','co_'+leg),('island_off','VSS')},drivers
        for gate,a,b in [('k_intx','tx_in_','inj_'),('k_otx','co_','out_tx_')]:
            assert any(g==gate and {d,s}=={a+leg,b+leg} for d,g,s,_ in mos)
    for node,gates in {'k_intx':{'dir_tx_b','en_b','inj'},'k_orx':{'dir_tx','rx_direct','en_b'},
                       'k_rxd':{'rx_direct_b','en_b'},'k_otx':{'dir_tx_b','en_b'}}.items():
        assert {g for d,g,s,_ in mos if {d,s}=={node,'VSS'}}==gates,node

def measure(d):
    a=np.loadtxt(d/'tran.txt.gz')
    assert a.shape==(5,4) and np.isfinite(a).all()
    assert np.array_equal(a[:,0],np.arange(1,10,2)*1e6)
    return dict(zip(['core','adc_input','tx_output'],map(float,a[2,1:])))

def run():
    spi=ev/'spi-r3.json'
    if '--rtl' in sys.argv:
        assert subprocess.check_output([sys.executable,'-B',str(here/'spi_r3.py')])==spi.read_bytes()
    pins=json.loads(spi.read_text())['tx_direct']
    report=dict(stream=filled['stream'],top=tap.sha(top),rtl=tap.sha(spi),channels={})
    for ch in 'iq':
        tag='bbfilter_'+ch
        cell=filled['cells'][tag]
        master=repo/cell['gds']
        assert tap.sha(master)==cell['sha']
        lvs=master.with_suffix('.lvs.spice')
        net=lvs.read_text()
        check_circuit(ch,net,top.read_text())
        bad=net.replace('k_rxd rx_in_p','k_rxd tx_in_p').replace('rx_in_p k_rxd','tx_in_p k_rxd')
        try:check_circuit(ch,bad,top.read_text())
        except AssertionError:pass
        else:raise AssertionError('missed wrong input')
        info=dict(master=cell['sha'],lvs=tap.sha(lvs))
        for source in ['dac','mix']:
            d=ev/f'path-{ch}-{source}'
            with tempfile.TemporaryDirectory() as td:
                tmp=Path(td)/'test'
                build(tmp,ch,source)
                for name in ['inputs.json','tb.cir']:
                    assert (d/name).read_bytes()==(tmp/name).read_bytes()
            lines=(d/'tb.cir').read_text().splitlines()
            for pin in (tag+'_en','bbfilter_dir_tx','bbfilter_inj','bbfilter_rx_direct'):
                v,=[float(l.split()[3]) for l in lines if l.startswith('Vfc') and l.split()[1]=='c_'+pin]
                assert v==3.3*pins[pin]
            info[source]=dict(**measure(d),trace=hashlib.sha256(gzip.decompress((d/'tran.txt.gz').read_bytes())).hexdigest())
        assert info['dac']['tx_output']>.9 and info['dac']['adc_input']<.001
        assert info['mix']['adc_input']>.9 and info['mix']['tx_output']<.001
        report['channels'][ch]=info
    return report
if __name__=='__main__':
    result=run()
    if '--render' in sys.argv:print(json.dumps(result,indent=2))
    else:
        assert result==json.loads((ev/'path-report.json').read_text())
        print('R3 unavailable. Both ADC inputs select the RX mixer. No loopback SNDR or ENOB.')
