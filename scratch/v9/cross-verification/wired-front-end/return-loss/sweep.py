"""Differential impedance sweep at two reference planes, using wired FE op decks."""
import hashlib,json,shutil,sys
from pathlib import Path

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def rescale(base,sheet):
    rows=base.splitlines()
    for leg in 'pn':
        ids=[i for i,row in enumerate(rows) if row.startswith('Rhs') and ('hs'+leg in row)]
        assert ids
        factor=sheet['HSRX_'+leg.upper()]/sum(float(rows[i].split()[-1]) for i in ids)
        for i in ids:
            resistor,ohms=rows[i].rsplit(' ',1)
            rows[i]=resistor+' '+format(float(ohms)*factor,'.14g')
    return '\n'.join(rows)+'\n'

def build(base,plane,sheet=None):
    if sheet:
        base=rescale(base,sheet)
    header,rest=base.split('VTPI tpi 0 0\n')
    package='.subckt cobp'+rest.split('.subckt cobp')[1].split('VTVCM')[0]
    receiver='VTVCM'+rest.split('VTVCM')[1].split('.control')[0]
    if plane=='board':
        body=package+receiver
        port='bp bn'
    elif plane=='die':
        body=receiver
        port='pdp pdn'
    else:
        body='Rref pdn 0 1e12\nRstandard pdp pdn '+plane+'\n'
        port='pdp pdn'
    pos,neg=port.split()
    return header+body.replace('physical-r-typ.spice','physical-r-typ-rail.spice')+f"""Vpos vacp 0 dc 0 ac 1
Vneg vacn 0 dc 0 ac 1 180
Rpos vacp acp 50
Rneg vacn acn 50
Cpos acp {pos} 1m
Cneg acn {neg} 1m
.control
set numdgt=15
save v({pos}) v({neg})
ac lin 1250 2.5meg 3125meg
let zd=v({pos})-v({neg})-1
set wr_singlescale
wrdata gamma.dat zd
quit
.endc
.end
"""

if __name__=='__main__':
    import fl6
    fl6.f.ANALOG_IMAGE='sha256:490e0fc74972de2e995f1fd70e4ae3ed7f4a7457e1d922a999e270d7ec0460d7'
    fl6.f.DOCKER_LIMITS=['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
    pad=Path(sys.argv[2])
    record=json.loads((pad/'pc47-hspad-a6.json').read_text())
    name='physical-r-typ-rail.spice'
    assert sha(pad/name)==record['sha256'][name]
    sheet=json.loads(Path(sys.argv[3]).read_text())['native']['sheet_ohm'] if len(sys.argv)>3 else None
    for corner in ('min','max'):
        base=Path(sys.argv[1])/f'{corner}-FE_tt'
        src=base/'runs/FE_tt'
        meta=json.loads((base/'inputs.json').read_text())
        assert fl6.f.ANALOG_IMAGE==meta['image']
        hashes={Path(p).name:v for p,v in meta['inputs'].items()}
        shutil.copyfile(src/'op.cir',corner+'.cir')
        for plane in (['100','300'] if corner=='min' else [])+['die','board']:
            out=Path(corner+'-'+plane).resolve()
            out.mkdir()
            for p in src.glob('*.spice'):
                assert sha(p)==hashes[p.name]
                shutil.copyfile(p,out/p.name)
            shutil.copyfile(pad/name,out/name)
            deck=out/'ac.cir'
            deck.write_text(build((src/'op.cir').read_text(),plane,sheet))
            result=fl6.f.docker(meta['image'],out,'/foss/tools/bin/ngspice -b ac.cir > ac.log 2>&1')
            result.check_returncode()
            assert (out/'gamma.dat').is_file()
            print(out,sha(deck),flush=True)
