"""Measure wanted-tone gain and TIA DC shift in a pulsed-blocker transient."""
import argparse
import json
from pathlib import Path

import numpy as np

WANTED = 6e6
SAMPLES_PER_CYCLE = 16000


def window(t, outputs, end, cycles):
    sample = end-cycles/WANTED+np.arange(cycles*SAMPLES_PER_CYCLE)/(SAMPLES_PER_CYCLE*WANTED)
    data = np.array([np.interp(sample,t,v) for v in outputs])
    coef = 2*np.mean(data*np.exp(-2j*np.pi*WANTED*sample),axis=1)
    return float(np.linalg.norm(coef)), data.mean(axis=1)


def evaluate(path):
    data=np.loadtxt(path,skiprows=1)
    t=data[:,0]
    if t[0]>50.02e-9 or t[-1]<1549.98e-9 or np.any(np.diff(t)<=0):
        raise ValueError('recovery requires a complete monotonic 1.55 us waveform')
    outputs=data[:,1:3].T
    reference,dc=window(t,outputs,550e-9,2)
    result=[]
    # The blocker ramps from full amplitude to zero between 1050 and 1051 ns.
    # Windows beginning at or after 1051 ns contain only post-blocker samples.
    for delay_ns in (167,250,333.5,416.7,499):
        value,offset=window(t,outputs,1051e-9+delay_ns*1e-9,1)
        result.append(dict(window_end_after_release_ns=delay_ns,
                           gain_delta_dB=float(20*np.log10(value/reference)),
                           tia_dc_delta_iq_mV=list(1000*(offset-dc))))
    return dict(blocker_dBm=-15,wanted_dBm=-42,reference_Vpk_IQ_norm=reference,
                baseline_tia_dc_iq_V=list(dc),window_duration_ns=1e9/WANTED,post_release=result)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('waveform',type=Path)
    print(json.dumps(evaluate(parser.parse_args().waveform),indent=2))
