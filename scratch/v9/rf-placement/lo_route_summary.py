"""Join filled LO geometry, matched path lengths and unfilled DEF OpenRCX totals."""
import argparse
import hashlib
import json
import re
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('run', type=Path)
parser.add_argument('rcx', type=Path)
parser.add_argument('geometry', type=Path)
a = parser.parse_args()
hashes = {}

def read(path):
    with path.open('rb') as f:
        hashes[path.name] = hashlib.file_digest(f, 'sha256').hexdigest()
    return path

def load(path):
    return json.loads(read(path).read_text())

signals = {'LO_IP', 'LO_IN', 'LO_QP', 'LO_QN'}
read(a.run / 'fill/analog_filled.gds')
read(a.run / 'route/routed.def')
strict = load(a.run / 'strict.json')
if not strict['passed'] or strict['candidate_def_sha256'] != hashes['routed.def']:
    raise ValueError('protected route comparison failed or stale')
geom = load(a.geometry / 'lo01.json')
clear = load(a.geometry / 'lo-clearance.json')
stream = load(a.run / 'filled-lo-extraction.json')
if any(d['gds_sha256'] != hashes['analog_filled.gds'] for d in (geom, clear, stream)):
    raise ValueError('inconsistent filled stream')
paths = load(a.geometry / 'lengths.json')
if set(paths) != {'rx_pair', 'lo_txbuf'} or set(stream['signal_vertices']) != signals:
    raise ValueError('incomplete LO paths')
if sorted(stream['grounded']) != sorted(f'{b}/VSS_{i}' for b in paths for i in (1,2,3)):
    raise ValueError('incomplete grounding')
for entry in paths.values():
    if set(entry['routes']) != signals or len({row['length_um'] for row in entry['routes'].values()}) != 1:
        raise ValueError('LO length mismatch')
loads = {}
for corner in ('min', 'max'):
    text = read(a.rcx / f'top_{corner}.spef').read_text()
    if not re.search(r'^\*C_UNIT 1 PF$', text, re.M):
        raise ValueError('unexpected SPEF units')
    names = dict(re.findall(r'^(\*\d+) (LO_[IQ][PN])$', text, re.M))
    rows = {}
    for net, cap, conn in re.findall(r'^\*D_NET (\*\d+) (\S+)\n\*CONN\n(.*?)^\*CAP$', text, re.M|re.S):
        if net not in names:
            continue
        name = names[net]
        expected = ['pt_lo_ext', 'pt_lo_txbuf', 'pt_rxmix_' + name[3].lower()]
        if sorted(re.findall(r'\*D (\S+)', conn)) != expected or name in rows or not float(cap) > 0:
            raise ValueError((name, conn))
        rows[name] = float(cap)
    if set(rows) != signals:
        raise ValueError('incomplete LO loads')
    loads[corner] = rows
print(json.dumps(dict(inputs=hashes, spiral_geometry=geom, keepout=clear, extracted=stream,
                      paths=paths, unfilled_openrcx_total_pF=loads), indent=2))
