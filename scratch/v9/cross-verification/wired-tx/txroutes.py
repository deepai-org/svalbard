"""Convert the four v9 TX nets to distributed RC. Hold non-TX aggressors at AC ground."""
import re
import numpy as np
from pathlib import Path


def build(path):
    text=Path(path).read_text()
    if '*C_UNIT 1 PF' not in text or '*R_UNIT 1 OHM' not in text:
        raise ValueError('units')
    names, capacitors, lines, totals = {}, {}, [], {}
    for pin in ('MAIN_P','MAIN_N','POST_P','POST_N'):
        key,=re.findall(r'^(\*\d+) TX_'+pin+'$',text,re.M)
        header,body=text.split('*D_NET '+key+' ')[1].split('*END')[0].split('*CAP')
        pins=[r.split() for r in header.splitlines() if r.startswith('*I ')]
        assert len(pins)==2 and {p[-1] for p in pins}=={'pt_wiredtx8','pad_txpad'}
        for p in pins:
            assert p[1].endswith(':'+pin)
            names[p[1]]=pin if p[-1]=='pt_wiredtx8' else 'remote_'+pin
        cap,res=body.split('*RES')
        ohms=total=0.
        edges={}
        branches=[]
        for row in res.strip().splitlines():
            _,a,b,value=row.split()
            assert float(value)>0
            for node in (a,b):
                if node not in names:
                    assert node.startswith(key+':')
                    names[node]=pin+'_'+node.split(':')[1]
            x,y=names[a],names[b]
            edges.setdefault(x,[]).append(y)
            edges.setdefault(y,[]).append(x)
            branches.append((x,y,float(value)))
            lines.append(f'Rtxroute{len(lines)} {x} {y} {value}')
        index={n:i for i,n in enumerate(edges)}
        Y=np.zeros((len(index),len(index)))
        for x,y,r in branches:
            i,j=index[x],index[y]
            Y[i,i]+=1/r
            Y[j,j]+=1/r
            Y[i,j]-=1/r
            Y[j,i]-=1/r
        assert np.linalg.matrix_rank(Y)==len(index)-1
        Y[index['remote_'+pin],index['remote_'+pin]]+=1
        current=np.zeros(len(index))
        current[index[pin]]=1
        current[index['remote_'+pin]]=-1
        ohms=float(np.linalg.solve(Y,current)[index[pin]])
        assert ohms>0
        for row in cap.strip().splitlines():
            _,a,*other,value=row.split()
            ends=tuple(sorted((a,other[0] if other else '0')))
            assert capacitors.setdefault(ends,value)==value
            total+=float(value)
        assert abs(total-float(header.split()[0]))<1e-5
        totals[pin]=dict(ohm=ohms,pF=total)
    for (a,b),value in capacitors.items():
        x,y=names.get(a,'0'),names.get(b,'0')
        assert x!=y
        if float(value)>0:
            lines.append(f'Ctxroute{len(lines)} {x} {y} {value}p')
    return lines,totals
