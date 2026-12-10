"""Re-evaluate completed RF bench retries and bind them to their original decks."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import numpy as np

rf_tx = Path(__file__).resolve().parents[3] / 'projects/programmable_transceiver_platform/analog/rf_tx'
sys.path.insert(0, str(rf_tx))
from run_benches import evaluate

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('original', type=Path)
p.add_argument('original_decks', type=Path)
p.add_argument('audit', type=Path)
p.add_argument('output', type=Path)
p.add_argument('retries', nargs='+', type=Path)
args = p.parse_args()
doc = json.loads(args.original.read_text())
audit = json.loads(args.audit.read_text())
if set(audit) != set(doc['results']):
    raise ValueError('Audit does not cover the complete original bench')
targets = {name for name, findings in audit.items() if findings}
recovered = {}
for folder in args.retries:
    for name in (folder / 'cases.txt').read_text().splitlines():
        if name not in targets:
            continue
        if name in recovered:
            raise ValueError('Duplicate retry for '+name)
        original = (args.original_decks / (name + '.sp')).read_text()
        retry = (folder / (name + '.sp')).read_text()
        if original.count('.options klu') != 1 or retry != original.replace('.options klu', '.options itl4=250'):
            raise ValueError('Unexpected stimulus or circuit change on '+name)
        log = (folder / (name + '.log')).read_text()
        wave = folder / (name + '.txt')
        if 'simulation(s) aborted' in log or not wave.exists() or 'No. of Data Rows' not in log:
            raise ValueError('Incomplete simulation on '+name)
        times = np.loadtxt(wave, usecols=0, ndmin=1)
        stop = re.search(r'(?im)^tran\s+\S+\s+([0-9.eE+-]+)([pnum]?)\b', retry)
        if not stop:
            raise ValueError('Missing transient duration on '+name)
        end = float(stop[1]) * {'':1, 'p':1e-12, 'n':1e-9, 'u':1e-6, 'm':1e-3}[stop[2]]
        if len(times)<2 or not np.all(np.diff(times)>0) or times[-1]<end*(1-1e-8):
            raise ValueError('Incomplete or unordered waveform on '+name)
        row = evaluate(folder, {name:doc['results'][name]['meta']})[name]
        if 'error' in row:
            raise ValueError(f'{name}: {row["error"]}')
        json.dumps(row, allow_nan=False)
        doc['results'][name] = row
        recovered[name] = dict(samples=len(times), end_s=times[-1], target_end_s=end,
                               deck_sha256=hashlib.sha256(retry.encode()).hexdigest(),
                               wave_sha256=hashlib.sha256(wave.read_bytes()).hexdigest())
if set(recovered) != targets:
    raise ValueError(f'Missing {len(targets - recovered.keys())} required reruns')
doc['solver_retries'] = dict(options='.options itl4=250 in place of .options klu', cases=recovered)
args.output.write_text(json.dumps(doc, indent=1, allow_nan=False)+'\n')
