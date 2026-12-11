"""Solve for the -10 dBm RF power boundary with routed I/Q loads."""
from pathlib import Path
from types import SimpleNamespace
from scipy.optimize import brentq
import sys, json, functools
here=Path(__file__).resolve().parent
v8=here.parents[1]/'v8/rf-chain'
sys.path.insert(0,str(v8))
import tx_metrics as tx
root=Path(sys.argv[1])
levels=json.loads((here/'baseline-replay.json').read_text())['vin_V']
for code in [0,1,2,3,7,15]:
    group='v9b-filter-code2' if code==2 else 'v9b-filter-codes'
    opt=SimpleNamespace(dir=root/'trap-sweep/packet',dac_i=v8/'dac/released-dac-i.json',dac_q=v8/'dac/released-dac-q.json',
                        levels=levels,calibrate_iq=True,filters=root/'candidate-filters'/group/str(code))
    @functools.lru_cache(None)
    def run(rms):
        opt.rms=[rms]
        return tx.evaluate(opt)['cases'][0]
    saved=json.loads((root/f'trap-sweep/routed-command/code-{code}.json').read_text())['cases'][0]
    assert run(.50)==saved
    if run(1.1)['pout_dBm']<-10:
        result=dict(unbracketed=True,high=run(1.1))
    else:
        result=run(brentq(lambda x:run(x)['pout_dBm']+10,.50,1.1,xtol=1e-8))
        assert abs(result['pout_dBm']+10)<1e-5
    print(json.dumps(dict(code=code,case=result),allow_nan=False),flush=True)
