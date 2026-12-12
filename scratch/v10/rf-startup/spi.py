"""Exercise the v9 SPI and regulator interlock with reference clock gating."""
import sys,subprocess,tempfile,json
from pathlib import Path
root=Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform'
sys.path.insert(0,str(root/'tools/bringup'))
import sim_rtl as sim
from regs import Regs,CHIP_ID,ID,HASH,ABI
from sequence import PAYLOAD,ISLAND_BIT
if not __debug__:raise ValueError('Enable assertions')
pins=dict(ns='$time',bypass_low='byp_time',trunk_on='trunk_time',tx_on='tx_time',hf_on='hf_time',
          dist='analog.p_core_bias__C_core_refchain_dist_en_pll',idac='dut.c_biasgen_idac2_source',g='dut.c_cdr_g',otr='dut.c_cdr_otr',sel='dut.c_cdr_ref_sel',hf_en='dut.c_prescale_hf_en',ref='analog.p_rx_ref_in__EN',ready='dut.vreg_rx_ok',ring='analog.p_pll_cdr__EN',
          bias='analog.p_core_bias__EN_pll_ring_rx',cdr='analog.p_cdr__cdr_en',
          pfd='analog.p_cdr__pfd_mode',tx='dut.c_pll_tx_en',ps='dut.c_clockmux_ps',
          hf='analog.p_prescale_hf__D16',cs='dut.c_clockmux_cs',cycles='ref_count',
          rises='en_up',falls='en_down',last='last_up',off_ns='low_ns',
          band='analog.p_pll_cdr__BAND',kp='dut.c_pll_cdr_kp',
          mod='{dut.c_pll_cdr_n4,dut.c_pll_cdr_n8,dut.c_pll_cdr_n5,dut.c_pll_cdr_n10}')
sim.LOOP=sim.LOOP.replace('wire h2d_lb = dclk_d;', 'reg h2d_lb = 0; always #12.5 h2d_lb = ~h2d_lb;').replace(
' integer qn = 0;', ' integer byp_time=0,trunk_time=0,tx_time=0,hf_time=0;\n always @(negedge analog.p_pll_vreg2__BYP_CDR) byp_time=$time;\n always @(posedge analog.p_core_bias__C_core_refchain_dist_en_pll) trunk_time=$time;\n always @(posedge analog.p_pll_tx__EN) tx_time=$time;\n always @(posedge analog.p_prescale_hf__EN) hf_time=$time;\n integer en_up=0,en_down=0,last_up=0,last_down=0,low_ns=0;\n always @(posedge analog.p_pll_cdr__EN) begin en_up=en_up+1; last_up=$time; low_ns=last_up-last_down; end\n always @(negedge analog.p_pll_cdr__EN) begin en_down=en_down+1; last_down=$time; end\n integer ref_count = 0; always @(posedge ref_clk) ref_count = ref_count + 1;\n integer qn = 0;').replace(
'    default: $finish;', '    "S": $display("R 0 '+ ' '.join(['%0d']*len(pins))+'", '+', '.join(pins.values())+');\n    default: $finish;')
board='--board' in sys.argv
if board:
    assert sim.LOOP.count('#50;')==5
    sim.LOOP=sim.LOOP.replace('#50;', '#500;')
def build(chip,d):
    v=sim.build(chip,d)
    tb=d/'tb_bringup.sv'
    text=tb.read_text()
    assert text.count('always #10 ref_clk = ~ref_clk;')==1
    half=20 if board and chip=="wired" else 10
    tb.write_text(text.replace('always #10 ref_clk = ~ref_clk;', f"always #{half} ref_clk = analog.p_rx_ref_in__EN ? ~ref_clk : 1'b0;"))
    g=sim.TOP/chip/'generated'
    args=['iverilog','-g2012','-I',str(root/'rtl'),'-I',str(g),'-s','tb_bringup','-o',str(v),str(tb),str(g/'pt_analog_top_stub.sv')]+sorted(str(p) for p in (root/'rtl').glob('*.sv'))
    proc=subprocess.run(args,capture_output=True,text=True)
    if proc.returncode:raise RuntimeError(proc.stderr[-900:])
    return v

class Trace(sim.Sim):
    def _cmd(self, cmd):
        response=super()._cmd(cmd)
        if not cmd.startswith('S '):self.commands.append([cmd,response.strip()])
        return response

def run(chip,v,early,trunk=True):
    b=Trace(v,210.5)
    b.commands=[]
    result=dict(chip=chip,early_external_lo=early,trunk_enabled=trunk,samples=[],commands=b.commands)
    r=Regs(b,chip)
    def setfields(**kw):
        r.set(**kw)
        r.commit()
    def sample(label,**expected):
        obs=dict(zip(pins,map(int,b._cmd('S 0 0 0').split()[2:]),strict=True))
        result['samples'].append(dict(step=label,**obs))
        assert obs['ring']==obs['bias']
        assert all(obs[k]==value for k,value in expected.items()),expected
        return obs
    try:
        b.reset(True);b.wait_us(5);b.reset(False);b.wait_us(10)
        assert [r.read(a) for a in (0,8,9)]==[ID,ABI,HASH]
        assert r.status('status.chip.id')==CHIP_ID[chip]
        setfields(**{'core.aosc.enable':1,'refinput.state.state':2})
        setfields(**{'core.biasgen.ena':1,'core.refchain.bgap_ena':1})
        b.wait_us(100);r.clocks(9)
        setfields(**{'core.biasgen.ref_sel_vbg':1,'core.biasgen.ref_sel_coarse':1})
        mask=0
        for isl in ('debug','pll')+PAYLOAD[chip]:
            setfields(**{f'debug.island_power.{isl}':1})
            b.wait_us(20)
            mask|=257<<ISLAND_BIT[isl]
            assert r.read(10)==mask
        initial=sample('islands',dist=0,ref=1,cdr=0,ring=0,rises=0)
        if trunk:setfields(**{'core.refchain.dist_en_pll':1})
        sample('trunk',dist=int(trunk),idac=10,ring=0,cdr=0)
        if early:setfields(**{'rfpll.config.lo_mode':3})
        setfields(**{'pllvreg.config.tx_bypass':0,'pllvreg.config.rx_bypass':0})
        start=sample('regulate',ready=0)
        b.wait_us(220 if board and chip=="wired" else 110)
        end=sample('wait',ready=int(not early))
        assert end['cycles']-start['cycles']==(0 if early else 5500)
        setfields(**{'clockmux.config.ring_ref':3,'ring_l.config.enable':1})
        if chip=='rf' and not early:setfields(**{'rfpll.config.lo_mode':3})
        if chip=='rf':
            setfields(**{'clockmux.config.hf_prescale':4})
            sample('select',hf=1,hf_en=1,cs=0,ring=0)
        key='ring_c.config.line_pll' if chip=='rf' else 'cdr.state.state'
        active=1 if chip=='rf' else 2
        for i,value in enumerate([active,0,active]):
            setfields(**{key:value})
            last=sample('enable'+str(value),dist=int(trunk),g=2,otr=0,sel=0,band=1,kp=0,mod=0,ref=int(chip=='wired'),ready=int(not early),
                   tx=int(not early),cdr=int(bool(value)),ring=int(bool(value) and not early),
                   pfd=int(bool(value) and chip=='rf'),ps=4)
            assert last['rises']==(0 if early else (1,1,2)[i])
            assert last['falls']==initial['falls']+int(i>0 and not early)
        if not early:assert last['off_ns']>10000
        if chip=='rf':
            setfields(**{'debug.clk_select.conv_sample':5})
            sample('convert',hf=1,hf_en=1,cs=8,ring=int(not early))
        if not early:
            assert last['off_ns']==(100500 if board else 10050) and last['tx_on']-last['bypass_low']>=110000
            assert bool(last['trunk_on'])==trunk
        return result
    finally:b.close()
results=[]
for chip in ['rf','wired']:
    with tempfile.TemporaryDirectory() as tmp:
        v=build(chip,Path(tmp))
        for early in ([False,True] if chip=='rf' else [False]):results.append(run(chip,v,early))
        results.append(run(chip,v,False,False))
print(json.dumps(results,indent=2))
