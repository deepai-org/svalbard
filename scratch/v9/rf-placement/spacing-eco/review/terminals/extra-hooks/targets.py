from pathlib import Path
import json,re
root=Path('.')
deftext=(root/'route/routed.def').read_text()
nets=json.loads((root/'nets.json').read_text())
fixed=json.loads((root/'probe-pins.json').read_text())
names={n for n,v in nets.items() if v['cls']=='hook'}-fixed.keys()
assert names=={'VDD__HK50','VDD__HK54','VSS__HK249'}
out={n:fixed[n] for n in ('VDD__HK51','VSS__HK248')}
for n in sorted(names):
    out[n]={}
    for inst,pin in nets[n]['ends']:
        (master,x,y),=re.findall(r'^    - '+inst+r' (\w+) \+ FIXED \( (\d+) (\d+) \) N ;$',deftext,re.M)
        lef=(root/'lef'/(master+'.lef')).read_text()
        assert 'ORIGIN 0 0 ;' in lef
        port=lef.split('  PIN '+pin+'\n')[1].split('  END '+pin+'\n')[0]
        (layer,rect),=re.findall(r'LAYER (Metal\d) ; RECT ([0-9. ]+) ;',port)
        out[n][inst+'.'+pin]=[[layer,*[round(float(a)+int(b)/1000,6) for a,b in zip(rect.split(),(x,y,x,y),strict=True)]]]
print(json.dumps(out,indent=2))
