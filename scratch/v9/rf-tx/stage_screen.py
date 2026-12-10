"""Single-stage substitutions in the v8 packet model at matched output power."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy import optimize, signal

here = Path(__file__).resolve().parent
v8 = here.parents[1] / 'v8/rf-chain'
sys.path.insert(0, str(v8))
import tx_metrics as tx

base = json.loads((here / 'baseline-replay.json').read_text())
ref_case = base['cases'][0]
levels = np.array(base['vin_V'])
carrier = np.array([complex(*pair) for pair in base['carrier_Vpk']])
gain = carrier - carrier[0]
quad = complex(*base['signed_q_over_i'])
comp = base['host_iq_compensation']
x, ref = tx.mod.ofdm(np.random.default_rng(5))
cmd = signal.resample_poly(x, 2, 1)
taps = signal.remez(255,[0,9.7e6,10.4e6,20e6],[1,0],weight=[1,30],fs=40e6)
cmd = np.convolve(cmd,taps,mode='same')
cmd /= np.sqrt(np.mean(abs(cmd)**2))
tables = {}
for axis in ('i','q'):
    d = json.loads((v8 / f'dac/released-dac-{axis}.json').read_text())
    codes = np.array(d['codes'])
    volts = np.array([d['meas'][f'vcm{i}']-d['meas'][f'vn{i}'] for i in range(len(codes))])
    freq, re, im = np.loadtxt(v8 / f'filter/bbfilter_{axis}.dat').T
    n = len(cmd)*8+8192
    bins = np.fft.rfftfreq(n,1/tx.FS)
    h = np.interp(bins,freq,re)+1j*np.interp(bins,freq,im)
    tables[axis] = codes, volts, h

def packet(stage, rms):
    out = []
    for axis, samples in [('i',cmd.real+comp['i_from_q']*cmd.imag),('q',comp['q_scale']*cmd.imag)]:
        codes, volts, h = tables[axis]
        requested = samples*rms/.002
        if stage == 'ideal_dac':
            slope = (volts[codes==127]-volts[codes==-128]).item()/255
            v = requested*slope+np.interp(0,codes,volts)
        else:
            v = np.interp(np.clip(np.rint(requested),-512,511),codes,volts)
        zoh = np.repeat(v,8)
        if stage == 'ideal_reconstruction_filter':
            h = h[0].real*(bins<=10e6)
        out.append(np.fft.irfft(np.fft.rfft(zoh,n)*h,n)[:len(zoh)])
    u = out[0]+quad*out[1]
    amp = abs(u)
    z = np.interp(amp,levels,gain.real)+1j*np.interp(amp,levels,gain.imag)
    if stage == 'linear_mixer_driver_transfer':
        z = amp*gain[1]/levels[1]
    y = z*np.exp(1j*np.angle(u))
    if stage != 'zero_carrier_feedthrough':
        y += carrier[0]
    return y, float(amp.max())

def power(y):
    return 10*np.log10(np.mean(abs(y)**2)/.1)

results = {}
for stage in ['physical','ideal_dac','ideal_reconstruction_filter','linear_mixer_driver_transfer','zero_carrier_feedthrough']:
    rms = .5 if stage=='physical' else optimize.brentq(lambda a: power(packet(stage,a)[0])-ref_case['pout_dBm'],.1,.8,xtol=1e-9)
    y, peak = packet(stage,rms)
    dec = signal.resample_poly(np.pad(y.conj() if quad.imag<0 else y,(0,512)),1,tx.mod.OVS)
    evm = min(tx.mod.demod(dec[k:k+len(x)],ref) for k in range(12))
    spec = tx.mod.spectrum_metrics(y,tx.FS,include_worst_offset=True)
    upper,lower = spec.pop('aclr_dB_lower_upper')
    results[stage]=dict(input_rms_V=rms,pout_dBm=power(y),evm_dB=evm,aclr_lower_dB=lower,aclr_upper_dB=upper,peak_drive_V=peak,**spec)
assert abs(results['physical']['evm_dB']-ref_case['evm_dB'])<1e-8
assert all(abs(r['pout_dBm']-ref_case['pout_dBm'])<.005 for r in results.values())
print(json.dumps(results,indent=2))
