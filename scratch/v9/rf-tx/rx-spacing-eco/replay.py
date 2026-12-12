"""Check RX products by integrating I/Q phasors over a 500 ns window on a uniform time grid."""
import hashlib,json,sys
from pathlib import Path
import numpy as np

def audit(directory, reference):
    rows = {}
    for level, ref in json.loads(reference.read_text()).items():
        path=directory/f'rx{level}.dat'
        t,i,q=np.loadtxt(path,skiprows=1).T
        if not np.isfinite([t,i,q]).all() or not (np.diff(t)>0).all() or np.diff(t).max()>11e-12:
            raise ValueError('invalid time series')
        if max(abs(t[0]-50e-9),abs(t[-1]-550e-9))>10e-12:
            raise ValueError('incomplete time window')
        grid=np.linspace(50e-9,550e-9,65536,endpoint=False)
        signals=np.array([np.interp(grid,t,y) for y in (i,q)])
        amplitudes=np.linalg.norm(np.fft.rfft(signals,axis=1)[:,1:5],axis=0)*2/len(grid)
        fund=np.sqrt(amplitudes[1]*amplitudes[2])
        dbc=float(20*np.log10(max(amplitudes[0],amplitudes[3])/fund))
        if abs(dbc-ref['im3_dBc'])>0.1 or abs(fund/ref['fund_Vpk']-1)>0.001:
            raise ValueError(f'FFT/fit mismatch at {level} dBm: {dbc}, {fund}')
        rows[level]=dict(samples=len(t),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                         tones_Vpk=amplitudes.tolist(),im3_dBc=dbc,fit_delta_dB=dbc-ref['im3_dBc'])
    return rows

if __name__=='__main__':
    import gzip, subprocess, tempfile
    here = Path(__file__).resolve().parent
    screen = json.loads((here/'screen.json').read_text())
    loads = json.loads((here/'rx-loads.json').read_text())
    manifest = here.parents[3]/'projects/programmable_transceiver_platform/integration/signoff/eco/rf-ground-link.sha256'
    hashes = {name: digest for digest,name in map(str.split,manifest.read_text().splitlines())}
    if (hashes['chip/pt_chip_top.gds'] != screen['gds_sha256'] or
        hashes['route/routed.def'] != screen['def_sha256'] or
        loads['routed_def_sha256'] != screen['def_sha256'] or loads['spef_sha256'] != screen['spef_sha256']):
        raise ValueError('layout binding')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for level in ('-36','-30','-24'):
            stem = 'rx'+level
            data = gzip.decompress((here/(stem+'.dat.gz')).read_bytes())
            if hashlib.sha256(data).hexdigest() != screen['inputs'][stem]['dat']:
                raise ValueError(stem)
            (root/(stem+'.dat')).write_bytes(data)
        fit = root/'fit.json'
        subprocess.run([sys.executable,here.parent/'rx_two_tone.py',root,fit],check=True)
        rows = audit(root,fit)
        saved = json.loads((here/'fft.json').read_text())
        for level,row in rows.items():
            measured = row['im3_dBc']
            ref = screen['comparison'][level]
            if (row['sha256'] != saved[level]['sha256'] or
                abs(measured-saved[level]['im3_dBc']) > 1e-6 or
                abs(measured-ref['v9_dBc']) > .002 or
                abs(measured-ref['v9_fit_dBc']) > .002):
                raise ValueError(level)
            print(level, round(measured,3), 'dBc')
