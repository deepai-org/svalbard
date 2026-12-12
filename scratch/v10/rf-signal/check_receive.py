"""Verify generator provenance, rebuild decks and extract reproducible RF results."""
import gzip,io,json,sys,tempfile
from pathlib import Path
import numpy as np
from receive import build,here,digest
from stages import analyze

def check(src,archive):
    meta=json.loads((src/'inputs.json').read_text())
    phase=meta['phase']
    spec=[meta[n] for n in ('lo','stimulus','phase')]
    with tempfile.TemporaryDirectory() as d:
        ref=Path(d)/'deck'
        build(ref,*spec)
        for p in ref.iterdir():
            if archive or p.name in ('inputs.json','tb.cir'):
                assert p.read_bytes()==(src/p.name).read_bytes(),p.name
    names=['tran.txt'] if phase=='op' else ['tran.txt','analog.txt']
    if archive:
        assert (src/'sim.exit').read_text().strip()=='0'
        log=(src/'tb.cir.log').read_text()
        assert 'No. of Data Rows' in log
        data={name:(src/name).read_bytes() for name in names}
    else:
        data={name:gzip.decompress((src/(name+'.gz')).read_bytes()) for name in names}
    arrays=[np.loadtxt(io.BytesIO(data[name]),ndmin=2) for name in names]
    if phase=='op':
        assert arrays[0].shape==(1,5) and np.isfinite(arrays[0]).all()
        report={'op_V':dict(zip(['ip','in','qp','qn'],arrays[0][0,1:].tolist(),strict=True))}
    else:
        report=analyze(meta,*arrays)
    report['sha']={name:digest(raw) for name,raw in data.items()}
    if archive:
        dst=here/'evidence'/'-'.join(spec)
        dst.mkdir(parents=True,exist_ok=True)
        for name in ('inputs.json','tb.cir'):(dst/name).write_bytes((src/name).read_bytes())
        for name,raw in data.items():
            (dst/(name+'.gz')).write_bytes(gzip.compress(raw,compresslevel=3,mtime=0))
        (dst/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    else:assert json.loads((src/'report.json').read_text())==report
    print(*spec,report.get('op_V',report.get('adc')))
    return report

def test():
    with tempfile.TemporaryDirectory() as tmp:
        for lo in ['ideal','passive','cml']:
            for mode in ['plus','minus','mute']:
                for phase in ['op','screen','settled']:
                    d=Path(tmp)/('-'.join([lo,mode,phase]))
                    build(d,lo,mode,phase)
                    text=(d/'tb.cir').read_text()
                    assert 'Vinj' not in text and text.count('Xtap')==2
                    assert text.count('Cinj')==4
                    assert ('VCSL cmlsel 0 3.3' in text)==(lo=='cml')
                    assert ('Xcontact_lo ' in text)==(lo!='ideal')
                    assert ('Bs s 0 V=0.0*' in text)==(mode=='mute')
                    assert ('2395meg*time' in text)==(mode=='minus')
                    assert ('2405meg*time' in text)==(mode=='plus')
                    if phase!='op':
                        assert ('1895n 1000n 8p' in text)==(phase=='settled')
                        assert len(json.loads((d/'inputs.json').read_text())['codes'])==57
    print('27 deck builds verified')

if __name__=='__main__':
    if sys.argv[1:]==['--test']:test()
    else:check(Path(sys.argv[-1]),'--archive' in sys.argv)
