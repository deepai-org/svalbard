"""Compare routed TX stage gains against v8, using each run's own 30 mV reference."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def checked_trace(rcx, method, level):
    sweep = rcx / {'gear': 'fine-sweep', 'trap': 'trap-sweep'}[method]
    source = rcx/'carrier'/f'tx-{level}.sp'
    deck = sweep/source.name
    wave = sweep/'probes'/f'{level}.dat'
    trace = json.loads(deck.with_suffix('.json').read_text())
    model, _ = source.read_text().split('.control\n')
    if model.count('method=gear') != 1:
        raise ValueError('unexpected source solver')
    expected = model.replace('method=gear', 'method='+method) + (
        '.control\nsave v(lp) v(ln) v(ip_TXI_P) v(in_TXI_N) v(sp) v(sn) v(sp_TXS_P) v(sn_TXS_N)\n'
        'tran 2p 16n 0 2p\nlet out=v(lp)-v(ln)\nset wr_singlescale\n'
        f'wrdata probes/{level}.dat v(ip_TXI_P,in_TXI_N) v(sp,sn) v(sp_TXS_P,sn_TXS_N) out\n'
        'quit\n.endc\n.end\n')
    if deck.read_text() != expected:
        raise ValueError(f'{level}: changed circuit or probe deck')
    data = np.loadtxt(wave)
    if (data.shape != (trace['rows'], 5) or not np.isfinite(data).all()
            or data[0,0] != 0 or abs(data[-1,0]-16e-9) > 1e-15 or np.any(np.diff(data[:,0]) <= 0)):
        raise ValueError(f'{level}: incomplete transient')
    for name, path in [('source', source), ('deck', deck), ('wave', wave)]:
        if trace[name] != digest(path):
            raise ValueError(f'{level}: {name} checksum')
    return trace


def compare(rcx, method, levels):
    base = Path(__file__).resolve().parent
    v8 = base/'v8-six-level-stage-probes.json'
    ref = json.loads(v8.read_text())
    sweep = rcx / {'gear': 'fine-sweep', 'trap': 'trap-sweep'}[method]
    probes = ['0', '0.03', *levels]
    inputs = {v: checked_trace(rcx, method, v) for v in probes}
    analyzer = base/'carrier_phasors.py'
    candidate = json.loads(subprocess.check_output(
        [sys.executable, analyzer, sweep/'probes', '--levels', *probes]))
    results = {}
    for level in levels:
        row = {}
        for key, values in [('v8',ref), ('v9',candidate)]:
            gains = values[level]['normalized_gains']
            chain = sum(g['gain_change_dB'] for g in gains.values())
            def loaded(v):
                return complex(*values[v]['phasors_Vpk']['loaded_output'])
            direct = 20*np.log10(abs((loaded(level)-loaded('0'))/(loaded('0.03')-loaded('0')))*0.03/float(level))
            if abs(chain-direct) > 1e-8:
                raise ValueError('inconsistent stage gains')
            row[key] = dict(stages=gains, chain_gain_change_dB=chain)
        results[level] = row
    return dict(scope='2.44 GHz carrier diagnostic only. Each stage normalized to 30 mV after zero-drive subtraction.',
                candidate_solver=method, traces=inputs, v8_sha256=digest(v8), analyzer_sha256=digest(analyzer),
                routed_inputs={f:digest(rcx/f) for f in ('tx-route-loads.json','top_max.spef')}, levels=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rcx', type=Path)
    parser.add_argument('method', choices=['gear','trap'])
    parser.add_argument('--levels', nargs='+', choices=['0.4','0.7','1.2','1.8'], default=['0.4','0.7','1.2','1.8'])
    args = parser.parse_args()
    print(json.dumps(compare(args.rcx, args.method, args.levels), indent=2, allow_nan=False))
