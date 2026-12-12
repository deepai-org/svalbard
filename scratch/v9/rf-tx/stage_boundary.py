"""Single-stage substitutions in the routed v9 model at the -10 dBm boundary."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from scipy import optimize, signal

here = Path(__file__).resolve().parent
v8 = here.parents[1] / 'v8/rf-chain'
sys.path.insert(0, str(v8))
import tx_metrics as tx

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('code', type=int, choices=range(4))
parser.add_argument('--rcx', type=Path, help='Candidate extraction directory with power-boundary.jsonl')
args = parser.parse_args()
code = args.code
root = args.rcx or here/'filter-codes/ground-link'
out = root/'trap-sweep'
boundary = (root if args.rcx else out)/'power-boundary.jsonl'
if args.rcx:
    loads = json.loads((root/'tx-route-loads.json').read_text())
    with (root/'top_max.spef').open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != loads['spef_sha256']:
            raise ValueError('SPEF differs from routed loads')
    sources = (root/'boundary-inputs.sha256').read_text().splitlines()
    for key, name in [('routed_def_sha256','routed.def'), ('spef_sha256','top_max.spef')]:
        if [line[:64] for line in sources if Path(line[66:]).name == name] != [loads[key]]:
            raise ValueError('Boundary source mismatch for ' + name)
group = 'v9b-filter-code2' if code == 2 else 'v9b-filter-codes'
base = json.loads((out/f'routed-command/code-{code}.json').read_text())
ref_case, = [r['case'] for r in map(json.loads,boundary.read_text().splitlines()) if r['code']==code]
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
    freq, re, im = np.loadtxt(root/'candidate-filters'/group/str(code)/f'bbfilter_{axis}.dat').T
    n = len(cmd)*8+8192
    bins = np.fft.rfftfreq(n,1/tx.FS)
    h = np.interp(bins,freq,re)+1j*np.interp(bins,freq,im)
    tables[axis] = codes, volts, h

def packet(stage, rms):
    out = []
    for axis, samples in [('i',cmd.real+comp['i_from_q']*cmd.imag),('q',comp['q_scale']*cmd.imag)]:
        codes, volts, h = tables[axis]
        requested = samples*rms/.002
        if stage in ('ideal_dac','ideal_dac_limited'):
            slope = (volts[codes==127]-volts[codes==-128]).item()/255
            if stage == 'ideal_dac_limited':
                requested = np.clip(requested,-512,511)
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
for stage in ['physical','ideal_dac','ideal_dac_limited','ideal_reconstruction_filter','linear_mixer_driver_transfer','zero_carrier_feedthrough','fixed_command_linear']:
    scale = 1.
    if stage=='fixed_command_linear':
        rms = ref_case['input_rms_V']
        # Normalize the AC term only. Keep the measured feedthrough and DAC clipping.
        linear, peak = packet('linear_mixer_driver_transfer',rms)
        def scaled(factor):
            return (linear-carrier[0])*factor+carrier[0]
        scale = optimize.brentq(lambda k:power(scaled(k))-ref_case['pout_dBm'],.01,10.)
        y = scaled(scale)
        assert abs(peak-results['physical']['peak_drive_V'])<1e-10
    else:
        if stage=='physical':
            rms = ref_case['input_rms_V']
        else:
            def residual(a):
                return power(packet(stage,a)[0])-ref_case['pout_dBm']
            if residual(.1)*residual(1.1)>0:
                results[stage]=dict(unbracketed=True,upper_command_dBm=power(packet(stage,1.1)[0]))
                continue
            rms = optimize.brentq(residual,.1,1.1,xtol=1e-9)
        y, peak = packet(stage,rms)
    assert abs(power(y)-ref_case['pout_dBm'])<1e-5
    dec = signal.resample_poly(np.pad(y.conj() if quad.imag<0 else y,(0,512)),1,tx.mod.OVS)
    evm = min(tx.mod.demod(dec[k:k+len(x)],ref) for k in range(12))
    spec = tx.mod.spectrum_metrics(y,tx.FS,include_worst_offset=True)
    upper,lower = spec.pop('aclr_dB_lower_upper')
    results[stage]=dict(ac_scale=scale,input_rms_V=rms,pout_dBm=power(y),evm_dB=evm,aclr_lower_dB=lower,aclr_upper_dB=upper,peak_drive_V=peak,inside_table=bool(peak<=levels[-1]),**spec)
assert abs(results['physical']['evm_dB']-ref_case['evm_dB'])<1e-8
assert results['physical']['inside_table'] and results['fixed_command_linear']['inside_table']
for ours,theirs in [('aclr_upper_dB','aclr_dB_upper'),('aclr_lower_dB','aclr_dB_lower'),('mask_margin_dB','mask_margin_dB'),('peak_drive_V','peak_radial_drive_V')]:
    assert abs(results['physical'][ours]-ref_case[theirs])<1e-8
print(json.dumps(results,indent=2,allow_nan=False))
