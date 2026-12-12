"""Exercise the v9 SPI and regulator interlock with reference clock gating."""
import sys,subprocess,tempfile,json
from pathlib import Path
root=Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform'
sys.path.insert(0,str(root/'tools/bringup'))
import sim_rtl as sim
from regs import CommitError,Regs,CHIP_ID,ID,HASH,ABI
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
recover='--recover' in sys.argv
receiver='--receiver' in sys.argv
if recover:
    assert '--board' in sys.argv and not receiver
    pins['hs']='dut.c_clockmux_hs'
lo_mode=1 if '--passive' in sys.argv else 3
assert receiver or lo_mode==3
if receiver:
    assert '--board' in sys.argv
    pins.update({name:'dut.c_'+name for name in '''
        lo_ext lo_int lo_cmlsel qvco_en bias_dist_en_rf bias_dist_en_conv lna_en lna_ct lna_gain_lo lna_att
        rxmix_i_en rxmix_q_en rxmix_hib bbfilter_i_en bbfilter_q_en bbfilter_dir_tx
        bbfilter_rx_direct bbfilter_inj bb_tap_inj_en bbfilter_i_gain bbfilter_q_gain
        bbfilter_i_qt bbfilter_q_qt bbfilter_i_cut bbfilter_q_cut adc_i_en adc_q_en
        adc_ilen adc_acq refbuf_en'''.split()})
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
        mismatch={k:(obs[k],v) for k,v in expected.items() if obs[k]!=v}
        assert not mismatch,(label,mismatch)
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
        if early:setfields(**{'rfpll.config.lo_mode':lo_mode})
        setfields(**{'pllvreg.config.tx_bypass':0,'pllvreg.config.rx_bypass':0})
        start=sample('regulate',ready=0)
        b.wait_us(220 if board and chip=="wired" else 110)
        end=sample('wait',ready=int(not early))
        assert end['cycles']-start['cycles']==(0 if early else 5500)
        setfields(**{'clockmux.config.ring_ref':3,'ring_l.config.enable':1})
        if chip=='rf' and not early:setfields(**{'rfpll.config.lo_mode':lo_mode})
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
        if recover:
            # No payload or host transfer is active. Test mux dependencies
            # before attempting an actual second low interval.
            if chip=='rf':
                for consumer in ['conv_sample','host_clk']:
                    if consumer=='host_clk':
                        setfields(**{'debug.clk_select.conv_sample':0,'debug.clk_select.host_clk':5})
                    try:setfields(**{'ring_c.config.line_pll':0})
                    except CommitError as err:
                        assert 'ERROR_INFO[15:8]=0x35' in str(err),err
                    else:raise AssertionError('missing host_follow interlock')
                    sample('blocked '+consumer,ring=1,cdr=1,pfd=1,rises=2,falls=last['falls'],
                           cs=8 if consumer=='conv_sample' else 0,hs=2 if consumer=='host_clk' else 0)
                    # Repair the rejected shadow before committing other changes.
                    setfields(**{'ring_c.config.line_pll':1})
                setfields(**{'debug.clk_select.conv_sample':0,'debug.clk_select.host_clk':0})
                sample('clocks idle',ring=1,cdr=1,cs=0,hs=0)
            else:
                setfields(**{'ring_c.config.line_pll':1})
                setfields(**{'cdr.state.state':0})
                sample('line request remains',ring=1,cdr=1,pfd=1,rises=2,falls=last['falls'])
            setfields(**{'cdr.state.state':0,'ring_c.config.line_pll':0})
            sample('both clear',tx=1,dist=1,ring=0,cdr=0,pfd=0,ready=1,rises=2,falls=last['falls']+1)
            setfields(**{key:active})
            restarted=sample('restart',tx=1,dist=1,ring=1,cdr=1,pfd=int(chip=='rf'),ready=1,
                             rises=3,falls=last['falls']+1,cs=0,hs=0)
            assert restarted['off_ns']==100500
        if receiver:
            setfields(**{'core.refchain.dist_en_rf':1,'core.refchain.dist_en_conv':1})
            setfields(**{'refbuf.state.state':2,'adc.config.interleave':1,
                         'consolidation.bbfilter.direction':1,'lna.match.ctrim':9,
                         'bbfilter_i.trim.gain':2,'bbfilter_q.trim.gain':2,
                         'bbfilter_i.trim.cut':0,'bbfilter_q.trim.cut':0,
                         'bbfilter_i.trim.qt':6,'bbfilter_q.trim.qt':6})
            setfields(**{'adc_i.state.state':2,'adc_q.state.state':2,'debug.bb_tap.mode':4})
            sample('injection',cs=8,hf=1,hf_en=1,bbfilter_inj=1,bb_tap_inj_en=1,
                   rxmix_i_en=0,rxmix_q_en=0,adc_i_en=1,adc_q_en=1)
            setfields(**{'debug.bb_tap.mode':0})
            sample('isolated tap',bbfilter_inj=0,bb_tap_inj_en=0,rxmix_i_en=0,rxmix_q_en=0)
            setfields(**{'lna.state.state':2,'rxmix_i.state.state':2,'rxmix_q.state.state':2})
            sample('RX',cs=8,hf=1,hf_en=1,ref=0,ring=1,ready=1,dist=1,lo_ext=1,lo_int=int(lo_mode==3),lo_cmlsel=int(lo_mode==3),qvco_en=0,
                   bias_dist_en_rf=1,bias_dist_en_conv=1,lna_en=1,lna_ct=9,lna_gain_lo=0,lna_att=0,
                   rxmix_i_en=1,rxmix_q_en=1,rxmix_hib=1,bbfilter_i_en=1,bbfilter_q_en=1,
                   bbfilter_dir_tx=0,bbfilter_rx_direct=0,bbfilter_inj=0,bb_tap_inj_en=0,
                   bbfilter_i_gain=4,bbfilter_q_gain=4,bbfilter_i_qt=6,bbfilter_q_qt=6,
                   bbfilter_i_cut=0,bbfilter_q_cut=0,adc_i_en=1,adc_q_en=1,
                   adc_ilen=1,adc_acq=0,refbuf_en=1)
        return result
    finally:b.close()
results=[]
for chip in (['rf'] if receiver else ['rf','wired']):
    with tempfile.TemporaryDirectory() as tmp:
        v=build(chip,Path(tmp))
        if receiver or recover:
            results.append(run(chip,v,False))
            continue
        for early in ([False,True] if chip=='rf' else [False]):results.append(run(chip,v,early))
        results.append(run(chip,v,False,False))
print(json.dumps(results,indent=2))
