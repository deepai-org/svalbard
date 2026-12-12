"""Replay the K5 connectivity judge on an isolated Metal3 open."""
import hashlib,sys,tempfile
from unittest.mock import patch
from check_k5 import root,here,enable,changed,raw

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify():
    assert sha(root/'chip/manifest.json')=='08a7af5f8fc6f47b155a01cee02e3bfcc90b5ab14ff21777689a9dd737fd9f1e'
    assert sha(root/'lvs/pt_chip_top.ref.spice')=='df58e59a57319f8558e37449f0949b1099695337e0f08a750091b12d2ece1c9c'
    ref=here.parents[4]/'projects/programmable_transceiver_platform/integration/killers/k5_floating.py'
    assert sha(ref)=='13a30a0fb7da2e945eedb8b0e39950391e3600f2ba113875423266cd6d7981cd'
    # Load the original judge without launching extraction jobs.
    context={'__file__':str(ref)}
    with tempfile.TemporaryDirectory() as tmp,patch.object(sys,'argv',[str(ref),str(root),tmp]):
        exec(compile(ref.read_text().split('def lefdir():')[0],str(ref),'exec'),context)
    base=raw('top_raw')
    cut=raw('single')
    lost,added=changed(base,cut)
    assert lost==[enable] and sorted(added)==[(pin,) for pin in enable]
    for data in (base,cut):
        result=context['judge'](data)
        assert result['bound']==263
        assert not any(result[k] for k in ('UNBOUND','UNKNOWN','PIN_OPEN'))
        if data is base:
            assert not result['SPLIT'] and not result['SINGLE']
        else:
            split,=result['SPLIT']
            assert split['net']=='c_aosc_en' and split['pieces']==2
            ends={('aosc','EN'),('digital','c_aosc_en')}
            assert set(split['ends'])==ends and len(result['SINGLE'])==2
            assert {(x['inst'],x['pin']) for x in result['SINGLE']}==ends
            print('K5 detected the isolated c_aosc_en split and both singleton pins')
if __name__=='__main__':
    verify()
