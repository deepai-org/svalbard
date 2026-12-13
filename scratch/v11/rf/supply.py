"""PWR-12 common clamp test. Measure one cell of each type under stiff drive."""
import re,json,hashlib,sys
from pathlib import Path
here=Path(__file__).resolve().parent
project=here.parents[2]/'projects/programmable_transceiver_platform'
source=project/'verification/bootpath/models/gf180mcu_fd_io.spice'
startup=here.parents[1]/'v10/rf-startup'
def refinger(match):
    m,w,l,n=match.groups()
    k=float(n)
    while float(w)/k>50e-6:k*=2
    return f'm={float(m)*k:g} w={float(w)/k:g} l={l} nf=1'
def build(dest,corner,rise):
    assert rise in (1,11,12)
    lib,rc,temp={'tt':('typical','typical',27),'fastslow':('ff','ss',22),'ss':('ss','ss',32)}[corner]
    io=re.sub(r'\n\+\s*',' ',source.read_text())
    pdk='/foss/pdks/gf180mcuD/libs.tech/ngspice'
    deck=f'* Common supply pads {corner} {rise} us\n.include {pdk}/design.ngspice\n'
    for label,c in [('',lib),('res_',rc),('mimcap_',lib),('diode_',lib),('moscap_',rc)]:
        deck+=f'.lib {pdk}/sm141064.ngspice {label}{c}\n'
    deck+=f'.temp {temp}\n.option method=gear reltol=1e-3 rshunt=1e12 cshunt=1e-17\n'
    columns=[]
    for name,body in [('dvdd','v 0 0'),('dvss','v 0 v'),('cor','v 0 v 0')]:
        cell='gf180mcu_fd_io__'+name
        text=re.search(r'^\.SUBCKT '+cell+r' .*?^\.ENDS',io,re.M|re.S).group(0)
        text=re.sub(r'm=(\S+) w=(\S+) l=(\S+) nf=(\S+)',refinger,text)
        deck+=re.sub(r' (as|ad|ps|pd|nrd|nrs|sa|sb|sd)=\S+','',text)+'\n'
        deck+=f'V{name} {name} 0 PWL(0 0 {rise}u 3.3)\nX{name} {body.replace("v",name)} {cell}\n'
        columns.extend([f'v({name})',f'i(V{name})'])
    vec=' '.join(columns)
    deck+=f""".save {vec}
.control
set num_threads=1
set wr_singlescale
set numdgt=13
tran 5n 20u 0 5n
wrdata tran.txt {vec}
quit
.endc
.end
"""
    dest.mkdir()
    (dest/'tb.cir').write_text(deck)
    info=dict(image=json.loads((startup/'rcx/cdr.json').read_text())['report']['image'].split()[0],corner=corner,rise_us=rise,columns=columns,hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [source,Path(__file__),dest/'tb.cir']})
    (dest/'inputs.json').write_text(json.dumps(info,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]))
