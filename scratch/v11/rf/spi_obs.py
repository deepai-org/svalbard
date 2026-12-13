"""Check observation controls and reset shutoff through 1 MHz SPI on both chips."""
import sys,tempfile,json
from pathlib import Path
project=Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform'
sys.path.insert(0,str(project/'tools/bringup'))
import sim_rtl as sim
from regs import CommitError,Regs,ID,ABI,HASH
if not __debug__:raise RuntimeError('assertions required')
pins='clk_obs_en clk_obs_off clk_obs_s clk_obs_n obs_pre4_en clk_obs_oe'.split()
nets=['dut.'+('' if n=='clk_obs_oe' else 'c_')+n for n in pins]
assert sim.LOOP.count('#50;')==5 and sim.LOOP.count('default: $finish;')==1
sim.LOOP=sim.LOOP.replace('#50;', '#500;').replace('default: $finish;',
    '"S": $display("R 0 '+' '.join(['%0d']*len(pins))+'", '+', '.join(nets)+');\n    default: $finish;')
def check(chip,v):
    b=sim.Sim(v,210.5)
    r=Regs(b,chip)
    rows=[]
    def commit(**kwargs):
        r.set(**kwargs);r.commit()
    def sample(src,n,pll):
        values=list(map(int,b._cmd('S 0 0 0').split()[2:]))
        rows.append(dict(zip(pins,values,strict=True)))
        on=int(src!=0)
        pre={14:32,8:16}.get(src,0)*int(pll)
        assert values==[on,1-on,src,n,pre,on],(chip,src,n,pll,values)
    try:
        b.reset(True);b.wait_us(5);b.reset(False);b.wait_us(10)
        assert [r.read(a) for a in (0,8,9)]==[ID,ABI,HASH]
        sample(0,0,False)
        commit(**{'core.aosc.enable':1,'refinput.state.state':2})
        commit(**{'debug.island_power.debug':1})
        b.wait_us(20)
        for pll in [False,True]:
            if pll:
                commit(**{'debug.island_power.pll':1})
                b.wait_us(20)
            for src,n in [(8,0),(8,2),(8,0),(14,0),(14,2),(4,0),(9,0),(0,0),(8,0)]:
                if src==14 and n==0:
                    try:commit(**{'debug.clk_obs.source':14})
                    except CommitError as exc:
                        assert 'ERROR_INFO[15:8]=0x87' in str(exc)
                        rows.append(dict(rejected=str(exc)))
                        sample(8,0,pll)
                    else:raise AssertionError('missing break before make')
                if src and src!=r.get('debug.clk_obs.source') or src==14 and n==0:
                    commit(**{'debug.clk_obs.source':0,'debug.clk_obs.divider_log2':0})
                    sample(0,0,pll)
                commit(**{'debug.clk_obs.source':src,'debug.clk_obs.divider_log2':n})
                sample(src,n,pll)
        b.reset(True);b.wait_us(2)
        sample(0,0,False)
        return rows
    finally:b.close()
answers={}
for chip in ('rf','wired'):
    with tempfile.TemporaryDirectory() as tmp:
        answers[chip]=check(chip,sim.build(chip,Path(tmp)))
print(json.dumps(answers,indent=2))
