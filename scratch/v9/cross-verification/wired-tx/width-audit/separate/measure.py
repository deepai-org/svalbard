"""Extract the two-terminal resistance from each SPEF with unit terminal voltage."""
import hashlib,json,re
from pathlib import Path
import numpy as np
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def measure(path,net):
    s=path.read_text()
    assert '*R_UNIT 1 OHM' in s and '*C_UNIT 1 PF' in s
    key,=re.findall(r'^(\*\d+) '+net+'$',s,re.M)
    section=s.split('*D_NET '+key+' ')[1].split('*END')[0]
    a,b=re.findall(r'^\*I (\S+) ',section,re.M)
    rows=section.split('*RES')[1].strip().splitlines()
    ix={a:0,b:1}; edges=[]
    for row in rows:
        _,u,v,value=row.split()
        assert float(value)>0
        edges.append((ix.setdefault(u,len(ix)),ix.setdefault(v,len(ix)),1/float(value)))
    mat=np.zeros((len(ix),len(ix)))
    for i,j,g in edges:
        mat[i,i]+=g;mat[j,j]+=g;mat[i,j]-=g;mat[j,i]-=g
    volts=np.r_[1,0,np.linalg.solve(mat[2:,2:],-mat[2:,0])]
    amps=mat@volts
    assert amps[0]>0 and np.isclose(amps[0],-amps[1]) and np.allclose(amps[2:],0)
    return dict(ohm=1/amps[0],pF=float(section.split()[0]),branches=len(rows))
nets=[kind+'_'+leg for kind in ('TX_MAIN','TX_POST','HSRX') for leg in 'PN']
summary={}
for kind in ['native','narrow','intermediate']:
    d=Path(kind)
    layout=d/'route/routed.def'
    raw=layout.read_text()
    sig=raw.split('    - SIGW\n')[1].split(';')[0]
    if kind=='native':
        original=raw
        native=sig
        assert sha(layout).startswith('c26a9a5c')
    assert raw.replace(sig,native)==original
    assert re.sub(r'WIDTH \d+','',sig)==re.sub(r'WIDTH \d+','',native)
    sheet=json.loads((d/'sheet.json').read_text())
    assert len(sheet)==15
    row=summary[kind]=dict(def_sha256=sha(layout),widths_nm=list(map(int,re.findall(r'WIDTH (\d+)',sig))),
        sheet_ohm={x['net']:x['r_ohm'] for x in sheet if x['net'] in nets},
        legacy_failures=[x['net'] for x in sheet if not x['ok']])
    for corner in ('max','min'):
        spef=d/f'top_{corner}.spef'
        rc=int((d/f'{corner}.exit').read_text())
        row[corner]=dict(exit=rc)
        if rc:continue
        row[corner].update(sha256=sha(spef),nets={net:measure(spef,net) for net in nets})
        if kind=='native':
            ref=Path('../../../../killers/k4/wired/bootpath/spef')/spef.name
            assert all(measure(ref,n)==row[corner]['nets'][n] for n in nets)
print(json.dumps(summary,indent=2))
