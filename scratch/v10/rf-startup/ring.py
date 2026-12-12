"""RF line PLL startup sensitivity, settled supplies and lumped maximum SPEF loads."""
from pathlib import Path
import sys,hashlib,json,shutil,re
base=Path('/tmp/v9b-route-staging')
src=base/'rf813-ground-link/wired-review/cdr/startup/new-rc'
pr=Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform'
out=Path(sys.argv[1]).resolve()
out.mkdir()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
ref=json.loads((src/'startup.json').read_text())
spef=base/'rf813-clean-v2-rcx-preview/top_max.spef'
assert sha(spef).startswith('c9e921ee')
files=[src/'pt_pll_ring.rc.spice',src/'cdr.rcfix.spice',pr/'analog/timing/generated/prescale.ext.spice']
for p in files:
 if p.parent==src:assert sha(p)==ref['inputs'][p.name]
 shutil.copyfile(p,out/p.name)
assert sha(src/'tb.cir')==ref['inputs']['tb.cir']
s=(src/'tb.cir').read_text()
ic,=[l for l in s.splitlines() if l.startswith('.ic ')]
deck=s.split('.include ptrim')[0].replace('* C6_tt_2g4','* RF line-PLL tt 40 MHz H2D, 16x, prescale /16')
deck+=""".include prescale.ext.spice
VDD vdd 0 3.3
VREG vreg 0 2.95
VREF refs 0 PULSE(0 3.3 5n 200p 200p 12.3n 25n)
RREF refs ref 100
CREF ref 0 10f
VEN ens 0 PWL(0 0 2n 0 2.1n 3.3)
REN ens en 100
VENR ensr 0 PWL(0 0 2n 0 2.1n 3.3)
RENR ensr enr 100
IRB vreg ribias PWL(0 0 2n 0 2.1n 10u)
RIB en ib 260k
VPRE pre 0 1.1427
VPC pc 0 PWL(0 3.3 25n 3.3 26n 0)
SPRE vctrl pre pc 0 swpre
.model swpre sw vt=1.65 vh=0.1 ron=50 roff=1e12
.option rshunt=1e10
.options klu
.option method=gear maxord=2 reltol=2e-3 vntol=1e-5 abstol=1e-10
XPLL refp enr 0 0 holdp ribias ph0 ph1 ph2 ph3 ph4 ph5 ph6 ph7 lock fbck refo vctrl 0 0 0 0 0 0 0 0 0 0 0 0 0 vdd vreg 0 pt_pll_ring
XCDR vdd 0 ib en vdd 0 0 vdd 0 0 0 0 0 0 0 0 0 0 0 ibp holdp vctrl ref 0 refp pb 0 0 0 0 0 0 pt_cdr
XHF ph0 vdd 0 0 0 vdd hf vdd 0 pt_prescale
"""+ic+'\n'
raw=spef.read_text()
cap={}
for pin,node in zip('CDRPH[0] CDRPH[1] PRE_HF_CK CDR_REF CDR_HOLD CDR_VCTRL c_pll_cdr_en c_cdr_en BIAS_pll_ring_rx PLL_CDR_FBCK PLL_CDR_LOCK'.split(),'ph0 ph1 hf refp holdp vctrl enr en ribias fbck lock'.split(),strict=True):
 name,=re.findall(r'^(\*\d+) '+re.escape(pin)+'$',raw,re.M)
 val=float(raw.split('*D_NET '+name+' ')[1].splitlines()[0])
 cap[pin]=val
 deck+=f'C_{node} {node} 0 {val}p\n'
vec=' '.join(f'v({v})' for v in 'ph0 ph1 hf fbck refp holdp vctrl en enr ribias'.split())
deck+=f""".save {vec}
.control
set wr_singlescale
tran 5p 65n 0 4p uic
wrdata tran.txt {vec}
quit
.endc
.end
"""
for p,inst in zip(files,['XPLL','XCDR','XHF']):
 ports,=[l for l in p.read_text().replace('\n+',' ').splitlines() if l.lower().startswith('.subckt pt_')]
 call,=[l for l in deck.splitlines() if l.startswith(inst+' ')]
 assert len(ports.split())==len(call.split()) and ports.split()[1]==call.split()[-1],call
(out/'tb.cir').write_text(deck)
(out/'inputs.json').write_text(json.dumps(dict(image=ref['image'],cap_pF=cap,hashes={str(p):sha(p) for p in [*files,spef,src/'tb.cir',out/'tb.cir',Path(__file__)]}),indent=2))
