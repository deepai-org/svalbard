"""Reuse the board RTL replay and RX checks with the TX ring as converter source."""
from pathlib import Path
import sys
assert sys.argv[1:] in (['4'],['16'])
div=int(sys.argv[1])
code={4:2,16:4}[div]
mod={4:2,16:0}[div]
source=Path(__file__).resolve().parents[2]/'v10/rf-startup/spi.py'
s=source.read_text()
s=s.replace('lo_ext lo_int lo_cmlsel','clockmux_ws prescale_conv_en prescale_conv_d pll_tx_n4 pll_tx_n8 pll_tx_band lo_ext lo_int lo_cmlsel')
begin=s.index("        setfields(**{'clockmux.config.ring_ref'")
end=s.index("        if receiver:",s.index("        if recover:",begin))
s=s[:begin]+"""
        setfields(**{'clockmux.config.ring_ref':3,'ring_l.config.enable':1,'ring_l.config.modulus':mod})
        sample('tx',tx=1,ps=4,pll_tx_n4=int(mod==2),pll_tx_n8=0,ring=0,ready=1)
        setfields(**{'rfpll.config.lo_mode':lo_mode})
        sample('external',ref=0,tx=1,ready=1,lo_ext=1,lo_cmlsel=1)
        setfields(**{'debug.clk_select.wire_line':1,'clockmux.config.conv_prescale':code})
        sample('divide',clockmux_ws=1,prescale_conv_en=1,prescale_conv_d=1<<(code-1),cs=0)
        setfields(**{'debug.clk_select.conv_sample':1})
"""+s[end:]
s=s.replace('cs=8,hf=1,hf_en=1','cs=1,tx=1,ps=4,clockmux_ws=1,prescale_conv_en=1,prescale_conv_d=1<<(code-1)').replace('ref=0,ring=1,ready=1','ref=0,ring=0,ready=1')
sys.argv=[str(source),'--board','--receiver']
exec(compile(s,str(source),'exec'),dict(__file__=str(source),code=code,mod=mod))
