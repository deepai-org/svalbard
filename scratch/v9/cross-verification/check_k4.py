"""Audit fresh K4 simulations against both release records, including transient endpoints."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess


def require(ok, context):
    if not ok:
        raise ValueError(context)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def waveform(deck):
    name = deck.name.removesuffix('.run.spice')
    text = deck.read_text()
    stop, = re.findall(r'(?im)^\.tran\s+\S+\s+([0-9.e+-]+[munp]?)\s', text)
    scale = {'m': 1e-3, 'u': 1e-6, 'n': 1e-9, 'p': 1e-12}
    end = float(stop.rstrip('munp')) * scale.get(stop[-1], 1.)
    signals, = re.findall(r'(?im)^wrdata /d/' + re.escape(name) + r'\.txt (.+)$', text)
    log = deck.with_name(name + '.log').read_text()
    require(not re.search(r'timestep too small|simulation.*aborted', log, re.I), name)
    count, = re.findall(r'No\. of Data Rows\s*:\s*(\d+)', log)
    last = -1.
    rows = 0
    with deck.with_name(name + '.txt').open() as stream:
        header = next(stream).lower().split()
        require(header == ['time'] + signals.lower().split(), name + ' vectors')
        for line in stream:
            values = list(map(float, line.split()))
            require(len(values) == len(header) and all(map(math.isfinite, values)), name + ' samples')
            require(values[0] >= last and (rows or values[0] == 0.), name + ' time')
            last = values[0]
            rows += 1
    require(rows == int(count) and rows > 1 and math.isclose(last, end, rel_tol=1e-6), name + ' endpoint')
    return dict(rows=rows, end_s=last)


def bind(source, run, chip, recorded):
    lines = source.read_text().splitlines()
    require([line for line in lines if line.startswith('chip ')] == ['chip pt_' + chip], chip)
    hashes = {}
    for rel in ('chip/pt_chip_top.gds', 'route/routed.def', 'chip/manifest.json'):
        actual = digest(run / rel)
        entries = [line for line in lines if line.startswith('run:' + rel + ' ')]
        require(entries == ['run:' + rel + ' ' + actual], (chip, rel, entries))
        require(recorded[rel]['actual'] == actual, (chip, rel, 'simulation mismatch'))
        hashes[rel] = actual
    return dict(source_sha256=digest(source), inputs=hashes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('workspace', 'rf_source', 'wired_source'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    root = args.workspace
    for manifest in ('simulation-inputs', 'simulation-results', 'wired-inputs', 'wired-spef'):
        subprocess.run(['sha256sum', '--quiet', '-c', manifest + '.sha256'], cwd=root, check=True)
    subprocess.run(['sha256sum', '--quiet', '-c', 'rcx-preview.sha256'], cwd=root.parents[1], check=True)
    run = root / 'first-pass'
    data = json.loads((run / 'k4_raw.json').read_text())
    chips = ('rf', 'wired')
    corners = ('tt', 'ss', 'ff')
    kinds = ('int34_float', 'int34_drive', 'pwr13_normal', 'pwr13_hazard', 'pwr13_safe_byp', 'spi_e2e')
    controls = {'neg_int34_open_pd_rf_tt', 'neg_por_stuck_wired_tt', 'neg_miso_broken_rf_tt'}
    names = {f'{k}_{c}_{t}' for k in kinds for c in chips for t in corners} | controls
    require(set(data['sim_status']) == names and set(data['negative_controls']) == controls, 'coverage')
    results = {}
    for name in sorted(names):
        status = data['sim_status'][name]
        require(status['ok'] and status['seconds'] > 0, name + ' cached or failed')
        results[name] = waveform(run / 'decks' / (name + '.run.spice'))
    binding = {c: bind(getattr(args, c + '_source'), root / c, c,
                       data['provenance']['pt_' + c]['hashes']) for c in chips}
    failures = [f'{k}_{c}_{t}' for k in kinds for c in chips for t in corners
                if data[k][f'pt_{c}_{t}']['pass'] is not True]
    missed = sorted(n for n in controls if data['negative_controls'][n]['defect_caught'] is not True)
    print(json.dumps(dict(binding=binding, waveforms=results, failures=failures,
                          missed_controls=missed, overall=data['overall']), indent=2))
    require(not failures and not missed and data['overall']['k4_pass'] is True, 'K4 verdict')


if __name__ == '__main__':
    main()
