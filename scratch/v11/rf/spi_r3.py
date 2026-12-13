"""Check the filter mode for R3 and force an illegal shadow commit."""
import sys,tempfile,json
from pathlib import Path
here=Path(__file__).resolve().parent
project=here.parents[2]/'projects/programmable_transceiver_platform'
sys.path.insert(0,str(project/'tools/bringup'))
import sim_rtl as sim
from regs import CommitError,Regs,ID,ABI,HASH

pins="""bbfilter_i_en bbfilter_q_en bbfilter_dir_tx bbfilter_rx_direct bbfilter_inj
dac_i_en dac_q_en dac_i_hold_zero dac_q_hold_zero adc_i_en adc_q_en adc_i_test adc_q_test
adc_ilen refbuf_en rxmix_i_en rxmix_q_en bb_tap_inj_en""".split()
assert sim.LOOP.count('#50;')==5 and sim.LOOP.count('default: $finish;')==1
sim.LOOP=sim.LOOP.replace('#50;', '#500;').replace('default: $finish;',
    '"S": $display("R 0 '+' '.join(['%0d']*len(pins))+'", '+', '.join('dut.c_'+s for s in pins)+');\n    default: $finish;')
class Trace(sim.Sim):
    def _cmd(self,cmd):
        response=super()._cmd(cmd)
        self.commands.append([cmd,response.strip()])
        return response

def run(b):
    b.commands=[]
    r=Regs(b,'rf')
    def commit(**kw):
        r.set(**kw)
        r.commit()
    def read():
        return dict(zip(pins,map(int,b._cmd('S 0 0 0').split()[2:]),strict=True))
    b.reset(True);b.wait_us(5);b.reset(False);b.wait_us(10)
    assert [r.read(a) for a in (0,8,9)]==[ID,ABI,HASH]
    commit(**{'core.aosc.enable':1,'refinput.state.state':2})
    commit(**{'core.biasgen.ena':1,'core.refchain.bgap_ena':1})
    b.wait_us(100);r.clocks(9)
    commit(**{'core.biasgen.ref_sel_vbg':1,'core.biasgen.ref_sel_coarse':1})
    for isl in ['debug','pll','rf','conv']:
        commit(**{'debug.island_power.'+isl:1})
        b.wait_us(20)
    commit(**{'core.refchain.dist_en_rf':1,'core.refchain.dist_en_conv':1})
    commit(**{'refbuf.state.state':2,'adc.config.interleave':1,
              'consolidation.bbfilter.direction':1})
    before=read()
    assert before['bbfilter_i_en']==before['bbfilter_q_en']==1
    assert before['bbfilter_rx_direct']==before['bbfilter_dir_tx']==0
    try:commit(**{'consolidation.bbfilter.rx_direct':1})
    except CommitError as e:
        rejection=str(e)
        assert 'ERROR_INFO[15:8]=0x1B' in rejection,rejection
    else:raise AssertionError('Rule 27 failed to reject RX + rx_direct')
    assert before==read()
    try:commit(**{'consolidation.bbfilter.direction':2})
    except CommitError as e:
        bbm=str(e)
        assert 'ERROR_INFO[15:8]=0x8B' in bbm,bbm
    else:raise AssertionError('RX to TX without isolation')
    assert before==read()
    commit(**{'consolidation.bbfilter.direction':0,'consolidation.bbfilter.rx_direct':0})
    isolated=read()
    assert isolated['bbfilter_i_en']==isolated['bbfilter_q_en']==0
    commit(**{'consolidation.bbfilter.direction':2,'consolidation.bbfilter.rx_direct':1,
              'adc_i.state.state':2,'adc_q.state.state':2,
              'dac_i.state.state':2,'dac_q.state.state':2,
              'dac_i.config.hold_zero':0,'dac_q.config.hold_zero':0})
    actual=read()
    high=set('bbfilter_i_en bbfilter_q_en bbfilter_dir_tx bbfilter_rx_direct adc_i_en adc_q_en dac_i_en dac_q_en adc_ilen refbuf_en'.split())
    assert actual=={n:int(n in high) for n in pins},actual
    return dict(rx=before,rejection=rejection,bbm=bbm,isolated=isolated,tx_direct=actual,commands=b.commands)
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        bus=Trace(sim.build('rf',Path(tmp)),210.5)
        try:print(json.dumps(run(bus),indent=2))
        finally:bus.close()
