"""Recompute RX interaction products by FFT of the time-domain residual."""
from pathlib import Path
import argparse
import hashlib
import json
import gzip
import numpy as np

here=Path(__file__).resolve().parent
ref=here.parents[1]/'v8/rf-chain'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def check(value, msg):
    if not value:
        raise ValueError(msg)


def samples(path):
    with gzip.open(path,'rt') as f:
        check(f.readline().split()==['time','vi','vq'],path)
        d=np.loadtxt(f)
    t=d[:,0]
    check(d.shape[1]==3 and np.isfinite(d).all() and (np.diff(t)>0).all(),path)
    check(abs(t[0]-50e-9)<1e-11 and abs(t[-1]-550e-9)<1e-11 and max(np.diff(t))<11e-12,path)
    grid=50e-9+np.arange(50000)*10e-12
    return np.array([np.interp(grid,t,y) for y in d[:,1:].T])


def amplitude(wave):
    return np.linalg.norm(np.fft.rfft(wave,axis=1)[:,1:5]*2/wave.shape[1],axis=0)


def evaluate(path, levels, screen=here/'rx-ground-link/screen.json'):
    v8=json.loads((ref/'rx-tt-mixed.json').read_text())
    raw=json.loads(screen.read_text())
    hashes={}
    def read(name):
        file=path/(name+'.dat.gz')
        hashes[name]=hashlib.sha256(gzip.decompress(file.read_bytes())).hexdigest()
        return samples(file)
    idle=read('zero')
    rows={}
    previous=None
    for lev in levels:
        pair=read('rx'+lev)
        check(hashes['rx'+lev]==raw['inputs']['rx'+lev]['dat'],'two-tone source')
        single4=read('tone4'+lev)
        single6=read('wanted'+lev)
        pair_amp=amplitude(pair)
        fund=np.sqrt(pair_amp[1]*pair_amp[2])
        resid=amplitude(pair-single4-single6+idle)[[0,3]]
        dbc=20*np.log10(resid/fund)
        row=dict(fundamental_Vpk=fund,mixed_2_8_MHz_Vpk=resid.tolist(),
                 mixed_2_8_MHz_dBc=dbc.tolist(),raw_v9_dBc=raw['comparison'][lev]['v9_dBc'])
        if previous:
            prior=rows[previous]['mixed_2_8_MHz_Vpk']
            row['slopes_dB_per_dB']=(20*np.log10(resid/prior)/(float(lev)-float(previous))).tolist()
        if lev in v8:
            row['v8_mixed_dBc']=v8[lev]['mixed_2_8_MHz_dBc']
        rows[lev]=row
        previous=lev
    return dict(rows=rows,sha256_uncompressed=hashes,screen=sha(screen),v8=sha(ref/'rx-tt-mixed.json'))


def bind(rcx):
    root=rcx/'rx-controls'
    for name,h in json.loads((root/'sources.json').read_text()).items():
        check(sha(name)==h,name)
    check(sha(root/'lna_extpr.spice')==sha(rcx/'rx/lna_extpr.spice'),'LNA')
    log={k:(deck,wave) for k,deck,wave in map(str.split,(rcx/'rx-controls.log').read_text().splitlines())}
    pair='sin(2*pi*2.404e9*time)+sin(2*pi*2.406e9*time)'
    for name,(deck,wave) in log.items():
        lev='-30' if name=='zero' else name[-3:]
        src=(rcx/'rx'/('rx'+lev+'.sp')).read_text()
        expr='0' if name=='zero' else pair.split('+')[int(name.startswith('wanted'))]
        target=root/(name+'.sp')
        check(src.count(pair)==1 and src.replace(pair,expr).replace('rx'+lev+'.dat',name+'.dat')==target.read_text(),name)
        check(sha(target)==deck and sha(root/(name+'.dat'))==wave,name)
    return log


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('rcx',type=Path,nargs='?',help='live RC extraction directory, or omit for archived replay')
    p.add_argument('--archive',type=Path,default=here/'rx-ground-link',
                   help='directory containing the matching two-tone screen and archived waveforms')
    a=p.parse_args()
    levels=['-36','-30','-24']
    if a.rcx:
        root=a.rcx/'rx-controls'
        check((a.rcx/'rx-controls.exit').read_text().strip()=='0','controls exit')
        log=bind(a.rcx)
    else:
        root=a.archive
        log=json.loads((root/'interaction.json').read_text())['controls']
    result=evaluate(root,levels,a.archive/'screen.json')
    check(set(log)=={'zero'}|{prefix+k for k in levels for prefix in ['tone4','wanted']},'control set')
    for name,h in result['sha256_uncompressed'].items():
        if not name.startswith('rx'):
            check(log[name][1]==h,name)
    import sys
    sys.path.insert(0,str(ref))
    import rx_mixed
    direct=rx_mixed.evaluate(root,[int(x) for x in levels])
    if a.rcx:
        check(json.loads((root/'mixed.json').read_text())=={str(k):v for k,v in direct.items()},'live phasors')
    for lev,row in result['rows'].items():
        for key in ('fundamental_Vpk','mixed_2_8_MHz_Vpk','mixed_2_8_MHz_dBc'):
            check(np.allclose(row[key],direct[int(lev)][key],rtol=1e-8,atol=1e-14),key)
    result['controls']=log
    print(json.dumps(result,indent=2,allow_nan=False))
