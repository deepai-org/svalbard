"""Check every extracted nonparasitic device against the intended ring edit."""
import sys, hashlib, gzip, json
from pathlib import Path
from collections import Counter
if not __debug__:raise RuntimeError('requires assertions')
here=Path(__file__).resolve().parent/'macro'
hashes={'old':'c5bf0dfa87463c34e5da4924db0aa7f377181dea0e86e42cdede76e825dc94ec',
        'new':'3b2023c944c0af990e2bf8cd0b8e551b28d1a10ad54777e0e36ea1661bd6cc6f'}
def sha(b):return hashlib.sha256(b).hexdigest()
def mos(d,g,s,b,model,w,l):
    return (model,*sorted([d,s]),g,b,int(w),int(l))
def devices(data):
    lines=data.decode().splitlines()
    assert '.option scale=5n' in lines
    result=Counter()
    for line in lines:
        if not line or line[0] in '*C.':continue
        name,*fields=line.split()
        if name.startswith('X') and fields[4] in ('nfet_03v3','pfet_03v3'):
            params=dict(pair.split('=') for pair in fields[5:])
            assert set(params)=={'w','l','ad','as','pd','ps'}
            result[mos(*fields[:5],params['w'],params['l'])]+=1
        else:
            assert name.startswith('D') or (name.startswith('X') and fields[3]=='ppolyf_u_1k')
            result[tuple(fields)]+=1
    return result
def verify(data):
    old,new=(devices(data[k]) for k in ('old','new'))
    assert sum(old.values())==804 and sum(new.values())==808
    expected=old.copy()
    for i in range(4):
        for a,b in ('NP','PN'):
            for kind,rail,bulk,w in [('nfet_03v3','VT','VSS',200),('pfet_03v3','VH','VDD',400)]:
                terminals=[f'XRING.{a}{i}',f'XRING.{b}{i}','XRING.'+rail,bulk,kind]
                dev=mos(*terminals,w,56)
                assert expected[dev]==1
                del expected[dev]
                expected[mos(*terminals,2*w,56)]+=1
    g,m='a_9000_79468#','a_12912_77156#'
    assert all(g not in dev and m not in dev for dev in old)
    expected.update([mos(g,'XHF.ENB','VDD','VDD','pfet_03v3',200,2800),
                     mos(g,g,m,'VSS','nfet_03v3',400,400),
                     mos(m,m,'VSS','VSS','nfet_03v3',400,400),
                     mos('VDD',g,'ATB_VCTRL','VSS','nfet_03v3',1600,200)])
    assert expected==new,(expected-new,new-expected)
    return {k:sha(v) for k,v in data.items()}

if __name__=='__main__':
    if len(sys.argv)>1:
        source=Path(sys.argv[1])
        data={}
        for key,digest in hashes.items():
            d=source/('ext-'+key)
            assert sha((d/'in.gds').read_bytes())==digest
            data[key]=(d/'flat.spice').read_bytes()
        r=verify(data)
        here.mkdir()
        for key,b in data.items():(here/(key+'.spice.gz')).write_bytes(gzip.compress(b,mtime=0))
        (here/'result.json').write_text(json.dumps(dict(gds=hashes,spice=r),indent=2)+'\n')
    data={key:gzip.decompress((here/(key+'.spice.gz')).read_bytes()) for key in hashes}
    assert dict(gds=hashes,spice=verify(data))==json.loads((here/'result.json').read_text())
    for wrong in [b'XRING.VT',b'XHF.ENB',b'ATB_VCTRL']:
        try:verify(dict(data,new=data['new'].replace(b'a_9000_79468#',wrong)))
        except AssertionError:continue
        raise AssertionError('accepted floor short')
    print('804 -> 808 devices verified, three injected shorts rejected')
