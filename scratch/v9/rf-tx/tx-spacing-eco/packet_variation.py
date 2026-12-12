"""Test fixed HE20 commands with five independent payloads at TT."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import json,sys
from types import SimpleNamespace
from unittest.mock import patch
import replay_packet
from replay import tools,here,read
v8=tools.parents[1]/'v8/rf-chain'
sys.path.insert(0,str(v8))
import tx_metrics as tx

def measure(packet):
    levels=read(tools/'baseline-replay.json')['vin_V']
    ofdm=tx.mod.ofdm
    rows=[]
    for code in (0,1,2,3,7,15):
        group='v9b-filter-code2' if code==2 else 'v9b-filter-codes'
        args=SimpleNamespace(dir=packet,dac_i=v8/'dac/released-dac-i.json',dac_q=v8/'dac/released-dac-q.json',
            levels=levels,calibrate_iq=True,filters=here/'candidate-filters'/group/str(code),
            rms=[v/1000 for v in (350,400,425,450,475,500,525,550,600,650,700)])
        for seed in range(5,10):
            def payload(rng):
                return ofdm(tx.np.random.default_rng(seed))
            with patch.object(tx.mod,'ofdm',payload):
                result=tx.evaluate(args)
            if seed==5:
                assert result['cases'][5]==read(here/f'routed-command/code-{code}.json')['cases'][0]
            rows.extend(dict(code=code,seed=seed,**r) for r in result['cases'])
        print('finished',code,flush=True)
    assert len(rows)==330
    out=here/'variation.json'
    if sys.argv[1:]==['--capture']:
        out.write_text(json.dumps(rows,indent=2,allow_nan=False)+'\n')
    assert rows==read(out)
    summarize(rows)

def summarize(rows):
    def shape(r):
        return (r['above_table_fraction']==0 and r['evm_dB']<=-27 and r['mask_margin_dB']>=0
                and min(r['aclr_dB_lower'],r['aclr_dB_upper'])>=28)
    for r in rows:
        assert r['meets_joint_MCS7_screen']==(shape(r) and r['pout_dBm']>=-10)
    print('joint passes',sum(r['meets_joint_MCS7_screen'] for r in rows))
    groups={}
    for r in rows:
        groups.setdefault((r['code'],r['input_rms_V']),[]).append(r)
    assert len(groups)==66 and sum(r['above_table_fraction']>0 for r in rows)==6
    assert not any(r['meets_joint_MCS7_screen'] for r in rows)
    valid={key:min(r['pout_dBm'] for r in group) for key,group in groups.items() if all(map(shape,group))}
    assert max(valid,key=valid.get)==(1,.475) and len(valid)==17
    for key,group in groups.items():
        assert {r['seed'] for r in group}==set(range(5,10))
        count=sum(map(shape,group))
        if count or key==(3,.5):
            print(key,count,'min power',round(min(r['pout_dBm'] for r in group),3),'worst EVM',round(max(r['evm_dB'] for r in group),3))

if __name__=='__main__':
    assert sys.argv[1:] in ([],['--capture'])
    replay_packet.run(measure)
