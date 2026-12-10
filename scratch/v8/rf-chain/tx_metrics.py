"""Evaluate HE20 with extracted DAC transfer, I/Q filters and loaded PA AM-AM/PM."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import signal

PROJECT = Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform'
sys.path.insert(0, str(PROJECT/'analog/rf_tx'))
import tx_modulation as mod

LEVELS = (0, .03, .1, .2, .4, .7, 1.0)
FS = mod.FS_BB*mod.OVS


def fundamental(path):
    data = np.loadtxt(path if path.exists() else path.with_suffix(".dat.gz"))
    t, v = data.T
    carrier = 2.44e9
    window = 6/carrier
    if t[-1] < 7.99e-9:
        raise ValueError(f'incomplete carrier transient in {path}')
    def amplitude(end):
        ti = end-window+np.arange(1200)*window/1200
        return 2*np.mean(np.interp(ti,t,v)*np.exp(-2j*np.pi*carrier*ti))
    return amplitude(t[-1]), amplitude(t[-1]-1/carrier)


def filter_dac(samples, axis, rms, args):
    dac = json.loads(getattr(args,'dac_'+axis).read_text())
    block = 'pt_dac_' + axis
    evidence = Path(__file__).resolve().parent
    geometry = json.loads((evidence/'geometry.json').read_text())[block]
    extraction = json.loads((evidence/'dac'/f'{axis}-extraction.json').read_text())
    if (dac.get('gds_sha256') != 'sha256:'+geometry['gds_sha256']
            or dac.get('netlist_sha256') != 'sha256:'+extraction[block+'.rc.spice_sha256']):
        raise ValueError(f'{block} transfer table does not match the release extraction')
    if dac.get('corner') != ['typical', 27.0, 3.3] or dac.get('rc') != 0 or not dac.get('monotonic_at_sampled_codes'):
        raise ValueError(f'{block} requires a completed monotonic tt transfer table')
    codes = dac['codes']
    response = [dac['meas'][f'vcm{i}']-dac['meas'][f'vn{i}'] for i in range(len(codes))]
    requested = np.rint(samples*rms/.002)
    command = np.clip(requested, -512, 511)
    volts = np.interp(command,codes,response)
    zoh = np.repeat(volts,8)
    freq, real, imag = np.loadtxt((args.filters or args.dir)/f'bbfilter_{axis}.dat').T
    # Zero pad for the extracted filter impulse response at either boundary.
    n = len(zoh)+8192
    bins = np.fft.rfftfreq(n,1/FS)
    transfer = np.interp(bins,freq,real)+1j*np.interp(bins,freq,imag)
    filtered = np.fft.irfft(np.fft.rfft(zoh,n)*transfer,n)[:len(zoh)]
    return filtered, float(np.mean(command != requested))


def evaluate(args):
    response, checks = [], []
    levels = args.levels
    for level in levels:
        z, previous = fundamental(args.dir/f'tx-{level:g}.dat' if level != 1 else args.dir/'tx-1.0.dat')
        response.append(z)
        checks.append(float(abs(z-previous)))
    leak = response[0]
    gain = np.asarray(response)-leak
    # Signed small-signal sweeps isolate each arm from carrier feedthrough.
    ip, im, qp, qm = [fundamental(args.dir/name)[0] for name in
                      ('tx-0.03.dat', 'in.dat', 'qp.dat', 'qn.dat')]
    quadrature = (qp-qm)/(ip-im)
    x,ref = mod.ofdm(np.random.default_rng(5))
    shaped = signal.resample_poly(x,2,1)
    taps = signal.remez(255,[0,9.7e6,10.4e6,20e6],[1,0],weight=[1,30],fs=40e6)
    shaped = np.convolve(shaped,taps,mode='same')
    shaped /= np.sqrt(np.mean(abs(shaped)**2))
    i_command, q_command = shaped.real, shaped.imag
    compensation = None
    if args.calibrate_iq:
        # Host correction precedes quantization. Calibrate from signed mixer
        # gain, near-DC filter gain, and the measured central DAC code slope.
        slopes = []
        for axis in ('i', 'q'):
            dac = json.loads(getattr(args,'dac_'+axis).read_text())
            lo, hi = [dac['codes'].index(code) for code in (-128,127)]
            def diff(index):
                return dac['meas'][f'vcm{index}']-dac['meas'][f'vn{index}']
            _, real, imag = np.loadtxt((args.filters or args.dir)/f'bbfilter_{axis}.dat',max_rows=1)
            slopes.append((diff(hi)-diff(lo))/255*complex(real,imag))
        ratio = quadrature*slopes[1]/slopes[0]
        q_scale = 1/abs(ratio.imag)
        i_from_q = -ratio.real*q_scale
        i_command = shaped.real+i_from_q*shaped.imag
        q_command = q_scale*shaped.imag
        compensation = dict(q_scale=q_scale, i_from_q=i_from_q)
    cases = []
    for rms in args.rms:
        i_volts,i_clip = filter_dac(i_command,'i',rms,args)
        q_volts,q_clip = filter_dac(q_command,'q',rms,args)
        u = i_volts+quadrature*q_volts
        magnitude = abs(u)
        radial = np.interp(magnitude,levels,gain.real)+1j*np.interp(magnitude,levels,gain.imag)
        y = radial*np.exp(1j*np.angle(u))+leak
        # Retain the complete packet when compensating filter and DAC delay.
        demodulated = y.conj() if quadrature.imag < 0 else y
        dec = signal.resample_poly(np.pad(demodulated,(0,512)),1,mod.OVS)
        choices = [(mod.demod(dec[k:k+len(x)],ref),k) for k in range(12)]
        evm,delay = min(choices)
        spectrum = mod.spectrum_metrics(y,FS,include_worst_offset=True)
        # The shared routine integrates +20 MHz first and -20 MHz second.
        upper, lower = spectrum.pop('aclr_dB_lower_upper')
        power = 10*np.log10(np.mean(abs(y)**2)/.1)
        outside = float(np.mean(magnitude>levels[-1]))
        meets = (outside==0 and power>=-10 and evm<=-27 and min(lower,upper)>=28
                 and spectrum['mask_margin_dB']>=0)
        cases.append(dict(aclr_dB_upper=upper, aclr_dB_lower=lower, input_rms_V=rms,pout_dBm=power,
                          evm_dB=evm,alignment_samples=delay,
                          clipped_dac_fraction_i=i_clip, clipped_dac_fraction_q=q_clip,
                          peak_radial_drive_V=float(np.max(magnitude)),
                          above_table_fraction=outside, within_table=(outside==0),
                          meets_joint_MCS7_screen=bool(meets),
                          **spectrum))
    return dict(host_iq_compensation=compensation, signed_q_over_i=[quadrature.real,quadrature.imag], vin_V=levels,carrier_Vpk=[[z.real,z.imag] for z in response],
                adjacent_window_delta_Vpk=checks,cases=cases)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('dir','dac_i','dac_q'):
        parser.add_argument(arg,type=Path)
    parser.add_argument('--calibrate-iq', action='store_true', help='apply nominal static host I/Q predistortion before the DACs')
    parser.add_argument('--filters', type=Path, help='directory containing the two measured filter responses')
    parser.add_argument('--levels', nargs='+', type=float, default=LEVELS)
    parser.add_argument('--rms', nargs='+', type=float, default=(.03,.06,.1,.15,.2,.25))
    args = parser.parse_args()
    if len(args.levels)<3 or args.levels[0]!=0 or any(np.diff(args.levels)<=0):
        parser.error('levels must start at zero and increase through at least two measured drives')
    print(json.dumps(evaluate(args),indent=2))
