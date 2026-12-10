"""Run one PC-84 high-metal-R 1 kV pad control and its v6 LNA stress comparison."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
ANALOG = ROOT / 'projects/programmable_transceiver_platform/analog'
SUITE = ROOT / 'scratch/pads-core/esdopt/rf'
sys.path[:0] = [str(SUITE), str(ANALOG / 'pads'), str(ANALOG / 'rf_rx')]
import esd3
import hbm_core_screen as hbm
import lna_spiral


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def connect_lna(source):
    defs = hbm.subckts(source.read_text())
    ports = defs['pt_lna']['ports']
    connected = {'rf_in_p': 'PAD_P', 'rf_in_n': 'PAD_N', 'VDD': 'CORE_D', 'VSS': 'VSSS'}
    binding = {p: connected.get(p, 'u_' + p) for p in ports}
    lines, devices = [], []
    hbm.flatten(defs, 'pt_lna', binding, 'core_', lines, devices)
    lines.append('RcoreD CORE_D DVDDF 1')
    spiral_ports = {'src_p', 'src_n', 'tail', 'vtk', 'tank_p', 'tank_n'}
    for port in ports:
        if port not in connected and port not in spiral_ports:
            lines.append(f'Rbias_{port} u_{port} VSSS 100k')
    lines.extend([lna_spiral.subckt(), lna_spiral.subckt_deg()])
    for leg in ('p', 'n'):
        lines.append(f'Xtank_{leg} u_vtk u_tank_{leg} VSSS pt_lna_ind')
        lines.append(f'Xsource_{leg} u_src_{leg} u_tail VSSS pt_lna_deg')
    return '\n'.join(lines), devices


def stress(values, devices):
    rows = []
    for m in devices:
        g = max(np.abs(values[m['G']] - values[m[t]]).max() for t in 'DSB')
        ds = np.abs(values[m['D']] - values[m['S']]).max()
        rows.append(dict(device=m['name'], model=m['model'], gate_v=g, vds_v=ds,
                         gate_fraction=g / hbm.TRANSIENT_LIMITS[m['model']],
                         vds_fraction=ds / hbm.VDS_LIMITS[m['model']]))
    return dict(mos=len(rows), worst_gate=max(rows, key=lambda r: r['gate_fraction']),
                worst_vds=max(rows, key=lambda r: r['vds_fraction']),
                exceeding=sum(bool(max(r['gate_fraction'], r['vds_fraction']) > 1) for r in rows))


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('case', choices=esd3.ALL)
    args.add_argument('simulator', type=Path)
    opts = args.parse_args()
    binary = opts.simulator.resolve()
    record = json.loads((SUITE / 'esd/r4h.json').read_text())
    esd3.RINGV = tuple(record['ring_ohm'][k] for k in ('dvdd_near', 'dvss_near', 'dvdd_far', 'dvss_far'))
    esd3.FAR = record['far_cells']
    esd3.SITECAP = record['sitecap'].split(',')
    pad = ANALOG / 'pads/generated/stress-safe-families/rf-pair/physical-r-high.spice'
    if digest(pad) != record['model_sha256']:
        raise ValueError('PC-84 pad model digest mismatch')
    model = esd3.load_model(pad)
    base, _, _ = esd3.deck(*model, opts.case, 'EXP(0 0.6667 5n 2n 15n 150n)',
                           'tran .1n 300n uic', 'high')
    base = '* PC84 high-R pad with v6 LNA diagnostic\n' + base.split('.control')[0]
    source = ANALOG / 'rf_rx/generated/lna.ext.spice'
    lna, devices = connect_lna(source)
    nodes = sorted({m[k] for m in devices for k in 'DGSB'} - {'0'})
    archived = next(r for r in record['results'] if r['case'] == opts.case and r['stimulus'] == 'hbm1kV')
    for mode in ('control', 'core'):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / '.spiceinit').write_text('set ngbehavior=hs\n')
            columns = ['PAD_P', 'VSSS', 'PAD_N']
            circuit = base
            if mode == 'core':
                columns.extend(nodes)
                circuit += lna + '\n'
            vectors = ' '.join(f'v({n})' for n in columns)
            deck = work / 'run.sp'
            deck.write_text(circuit + '\n.control\nset wr_singlescale\nset wr_vecnames\n'
                            'tran .1n 300n uic\n' + f'wrdata run.dat {vectors}\nquit\n.endc\n.end\n')
            with (work / 'run.log').open('w') as log:
                subprocess.run([str(binary), '-b', deck.name], cwd=work, stdout=log, stderr=log,
                               timeout=900, check=True)
            x = np.loadtxt(work / 'run.dat', skiprows=1)
            if x[-1, 0] < 299e-9 or not np.isfinite(x).all():
                raise ValueError('Incomplete waveform')
            values = dict(zip(columns, x[:, 1:].T, strict=True))
            values['0'] = np.zeros(len(x))
            peak = np.abs(values['PAD_' + opts.case[0]]).max()
            result = dict(case=opts.case, mode=mode, pad_peak_v=peak, lna=digest(source),
                          pad=digest(pad), simulator=digest(binary), end_s=x[-1, 0])
            if mode == 'control':
                result['archived_pad_peak_v'] = archived['pad_peak_abs_v']
                if abs(peak - archived['pad_peak_abs_v']) > .05:
                    raise ValueError(f'Pad-only control differs from PC-84: {result}')
            else:
                result.update(stress(values, devices))
            print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
