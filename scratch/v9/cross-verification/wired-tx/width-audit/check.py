import json,re
from pathlib import Path
layout=Path('readback/readback.def').read_text()
for w,y in [(280,30000),(560,60000),(1120,90000)]:
    rule=layout.split(f'- W{w}\n')[1].split(';')[0]
    assert f'Metal3 WIDTH {w} ' in rule
    route=layout.split(f'- N{w} ')[1].split(';')[0]
    assert f'NONDEFAULTRULE W{w}\n' in route
    assert f'ROUTED Metal3 ( 20000 {y} ) ( 120000 * )' in route
    values=[]
    for corner in ['min','max']:
        s=Path(f'straight/top_{corner}.spef').read_text()
        assert '*R_UNIT 1 OHM' in s and s.count('*RES')==3
        r,=re.findall(rf'\*RES\n1 P{w}_0 P{w}_1 ([0-9.]+)',s)
        values.append(float(r))
    print(w,*values,round(9000/w,4))
s=json.loads(Path('summary.json').read_text())
a,b=s['native'],s['narrow']
for corner in ['min','max']:
    assert a[corner]['exit']==b[corner]['exit']==0
    assert len(a[corner]['nets'])==6
    for n,x in a[corner]['nets'].items():
        ratio=b[corner]['nets'][n]['ohm']/x['ohm']
        sheet=b['sheet_ohm'][n]/a['sheet_ohm'][n]
        print(corner,n,round(ratio,5),round(sheet,5))
