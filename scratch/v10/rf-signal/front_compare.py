"""Compare matched upper, lower and muted mixer runs without qualifying R5."""
import json
import sys
from pathlib import Path
from front import verify

def matched(root,lo,case,phase,trim):
    path=root/f'front-{lo}-{case}-{phase}-{trim}'
    meta=json.loads((path/'inputs.json').read_text())
    expected=(lo,case,phase,trim)
    actual=tuple(meta[key] for key in ('lo','stimulus','phase','trim_dB'))
    if actual!=expected:
        raise ValueError(f'{path} expected {expected}, found {actual}')
    return verify(path)

def compare(rows):
    failures=[]
    for case,sign in [('plus',1),('minus',-1),('mute',0)]:
        item=rows[case]
        if abs(item['rf_peak_V']-.0282842712474619*abs(sign))>.0001:
            failures.append(case+' RF stimulus')
        if sign:
            if item['peak_bin']!=[3,3]:failures.append(case+' frequency')
            if abs(item['mixer']['q_minus_i_deg']-90*sign)>10:failures.append(case+' phase')
            for axis in ('i_peak_V','q_peak_V'):
                if item['mixer'][axis]<=rows['mute']['mixer'][axis]:
                    failures.append(case+' muted comparison '+axis)
        switches=item['switches']
        assert len(switches)==8
        for key,report in switches.items():
            assert report['periods']==1440
            if report['misses'] or report['highest_minimum_V']>.50:
                failures.append(case+' off '+key)
    return failures

def selftest():
    from copy import deepcopy
    import numpy as np
    from front import measure
    import tempfile, io
    t=np.arange(106251)*.008
    phase=2*np.pi*2.4*t
    lo=np.sin(phase)
    q=-np.cos(phase)
    rows={}
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)
        for case,sign in [('plus',1),('minus',-1),('mute',0)]:
            rf=.0282842712474619*abs(sign)*np.sin(phase+sign*2*np.pi*.005*t)
            x={'s':rf}
            for c,v in [('i',lo),('q',q)]:
                for leg,k in [('p',1),('n',-1)]:
                    x['l'+c+leg]=2+k*v
                    x['x'+c+'.x_'+leg]=1.5+0*t
                    x[('rfo_' if c=='i' else 'rfq_')+leg+'_mx']=1.5+k*rf
                    x['BB'+c.upper()+'_RX_'+leg.upper()+'_drv']=1.5+k*rf*v
            meta=dict(start=1000,end=1850,phase='settled',sense=sign,analog_nodes=list(x))
            (path/'inputs.json').write_text(json.dumps(meta))
            raw=io.BytesIO()
            np.savetxt(raw,np.column_stack([(1000+t)*1e-9,*x.values()]),fmt='%.8e')
            rows[case]=measure(path,raw.getvalue())
        # A valid ideal trace filed under a buffered path must fail before scoring.
        wrong=path/'front-cml-plus-settled-0'
        wrong.mkdir()
        (wrong/'inputs.json').write_text(json.dumps(dict(lo='ideal',stimulus='plus',phase='settled',trim_dB='0')))
        try:
            matched(path,'cml','plus','settled','0')
        except ValueError as error:
            assert 'expected' in str(error)
        else:
            raise AssertionError('accepted wrong LO')
    assert not compare(rows)
    for key,val in [('peak_bin',[4,3]),('rf_peak_V',0)]:
        bad=deepcopy(rows)
        bad['plus'][key]=val
        assert compare(bad)
    assert compare(dict(rows,minus=rows['plus']))
    assert compare(dict(rows,mute=rows['plus']))
    bad=deepcopy(rows)
    next(iter(bad['mute']['switches'].values()))['misses']=1
    assert compare(bad)==['mute off '+next(iter(bad['mute']['switches']))]
    print('Synthetic mixer controls and injected frequency, phase, RF, mute and switch faults verified')

if __name__=='__main__':
    if sys.argv[1:]==['--test']:selftest()
    else:
        lo,phase,trim=sys.argv[1:]
        assert phase in ['screen','settled']
        root=Path(__file__).resolve().parent/'evidence'
        rows={case:matched(root,lo,case,phase,trim) for case in ['plus','minus','mute']}
        failures=compare(rows)
        if failures:sys.exit(str(failures))
        print('Mixer diagnostic passed. Leakage, connected loading, recovered clock and R5 remain open.')
