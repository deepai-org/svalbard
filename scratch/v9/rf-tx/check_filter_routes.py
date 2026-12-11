"""Check the twelve AC decks and their gain summaries against the v9 route model."""
from pathlib import Path
import json
import math
import re
from hashlib import sha256
import numpy as np

here=Path(__file__).resolve().parent
folder=here/'filter-codes/ground-link'
base=here.parents[1]/'v8/rf-chain/decks'
route=json.loads((folder/'tx-route-loads.json').read_text())
root=folder/'candidate-filters'


def validate(text,axis,code):
    lines=text.splitlines()
    src=(base/f'filter_{axis}_ac.sp').read_text().splitlines()
    expected={}
    for leg in 'PN':
        for prefix in ('DAC'+axis.upper(),'BB'+axis.upper()+'_TX'):
            net=prefix+'_'+leg
            load=route['loads'][net]
            expected['R_'+net]=load['series_ohm']
            expected['C1_'+net]=expected['C2_'+net]=load['total_shunt_fF']*5e-16
    for bit in range(4):
        expected[f'Vbw{bit}']=3.3 if code & (1<<bit) else 0
    for bit in range(6):
        expected[f'Vgain{bit}']=3.3 if bit==2 else 0
    for orig,new in zip(src,lines,strict=True):
        key=orig.split()[0] if orig.strip() else ''
        if key in expected:
            if orig.split()[:-1]!=new.split()[:-1] or float(new.split()[-1])!=expected.pop(key):
                raise ValueError(key)
        elif orig!=new:
            raise ValueError(orig)
    if expected:
        raise ValueError(expected)


def main():
    assert route['routed_def_sha256'].startswith('72f54d6c') and route['spef_sha256'].startswith('2ffcea14')
    hashes={p.split('  ',1)[1]:p.split()[0] for p in (root/'results.sha256').read_text().splitlines()}
    for path,h in hashes.items():
        assert sha256((folder/path).read_bytes()).hexdigest()==h
    metrics={}
    for code in (0,1,2,3,7,15):
        group=root/('v9b-filter-code2' if code==2 else 'v9b-filter-codes')
        ref=json.loads((group/'summary.json').read_text())[str(code)]
        metrics[code]={}
        for axis in 'iq':
            case=group/str(code)
            text=(case/f'{axis}.sp').read_text()
            validate(text,axis,code)
            for bad in (text.replace('R_DAC','R_BAD'),text.replace('tx_in_p','tx_in_n'),
                        re.sub(r'(?m)^C2_BB.*',r'\g<0> 0',text)):
                try:validate(bad,axis,code)
                except ValueError:pass
                else:raise AssertionError('accepted wrong load')
            data=np.loadtxt(case/f'bbfilter_{axis}.dat')
            f,x,y=data.T
            assert np.isfinite(data).all() and (np.diff(f)>0).all() and f[0]==1000 and f[-1]==3e8
            gain=20*np.log10(abs(x+1j*y))
            for freq,db in ref[axis].items():
                assert math.isclose(np.interp(float(freq)*1e6,f,gain)-gain[0],db,abs_tol=1e-10)
            metrics[code][axis]=dict(rows=len(data),low_frequency_dB=gain[0],relative_dB=ref[axis])
    print(json.dumps(metrics,indent=2))


if __name__=='__main__':
    main()
