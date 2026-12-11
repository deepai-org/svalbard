"""Check both loop inputs and quantify PWL resampling before transistor simulation."""
import numpy as np
import gzip,json
from pathlib import Path
with np.load('word-max/sl_FE_tt.npz') as f:
    p,n,ui=f['p'],f['n'],float(f['ui'])
def read(deck,leg,expected):
    line,=[s for s in deck if s.startswith('VIN'+leg+' ')]
    assert line.endswith(') r=0')
    t,x=np.fromstring(line.split('PWL(')[1].split(')')[0],sep=' ').reshape(-1,2).T
    assert len(t)==381*16+1 and x[-1]==x[0] and np.diff(t).min()>0
    np.testing.assert_allclose(t,np.arange(len(t))*ui/16,rtol=5.01e-6,atol=0)
    np.testing.assert_allclose(x[:-1],expected[::4],atol=5.01e-6,rtol=0)
    return np.interp(np.arange(381*64)*ui/64,t,x)
for name in ('FL_tt','NEG_swap_tt','FL_tt_slrc'):
    deck=gzip.decompress(Path('word-decks',name+'.cir.gz').read_bytes()).decode().splitlines()
    pos,neg=(n,p) if name=='NEG_swap_tt' else (p,n)
    v=read(deck,'P',pos)-read(deck,'N',neg)
    if name=='FL_tt':ref=v
    else:np.testing.assert_array_equal(v,-ref if name=='NEG_swap_tt' else ref)
seq=[1]*7
while len(seq)<381:seq.append(seq[-7]^seq[-6])
patterns=np.array([np.roll(seq,i) for i in range(127)],bool)
v=ref.reshape(381,64)*1000
result={}
for mv in (0.,json.loads(Path('repeat-word.json').read_text())['first_period_midpoint']['threshold_mV']):
    errors=np.count_nonzero(patterns[:,:,None]!=(v>mv),axis=1)
    result[str(mv)]=dict(min_errors=int(errors.min()),exact_phases=np.flatnonzero(errors.min(axis=0)==0).tolist())
print(json.dumps(result,indent=2))
