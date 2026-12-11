"""Explore a single fixed threshold across all 381 symbols. No receiver trim is assumed."""
from pathlib import Path
import numpy as np
import json
from check_eye import check
def score(folder):
    eye=check(folder)
    with np.load(folder/'sl_FE_tt.npz') as f:v=(f['p']-f['n']).reshape(381,64)*1e3
    seq=[1]*7
    while len(seq)<381:seq.append(seq[-7]^seq[-6])
    assert seq[:127]*3==seq
    patterns=np.array([np.roll(seq,i) for i in range(127)],bool)
    zero=np.count_nonzero(patterns[:,:,None]!=(v>0)[None,:,:],axis=1)
    assert zero.min()==eye['min_bit_errors']
    def bounds(bits):
        return v[~bits].max(axis=0),v[bits].min(axis=0)
    low,high=map(np.array,zip(*(bounds(bits) for bits in patterns)))
    gaps=high-low
    i,j=np.unravel_index(gaps.argmax(),gaps.shape)
    threshold=(high[i,j]+low[i,j])/2
    assert (gaps[i,j]>0)==np.array_equal(v[:,j]>threshold,patterns[i])
    rotation,phase=np.unravel_index(np.where(zero==zero.min(),gaps,-np.inf).argmax(),gaps.shape)
    errors=np.flatnonzero(patterns[rotation]!=(v[:,phase]>0))
    return dict(zero_mV=dict(best_phase=int(phase),rotation=int(rotation),errors=errors.tolist(),
        error_mV=v[errors,phase].tolist(),exact_phases=eye['exact_phases']),
        best_gap=dict(phase=int(j),rotation=int(i),low_max_mV=low[i,j],high_min_mV=high[i,j],
            separation_mV=gaps[i,j],midpoint_mV=threshold,exact_phases=np.where(gaps.max(axis=0)>0)[0].tolist()))
print(json.dumps({k:score(Path(k)) for k in ['word-max','min-FE_tt','max-FE_tt']},indent=2))
