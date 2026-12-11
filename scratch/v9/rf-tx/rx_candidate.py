"""Bind the routed RX sweep to its circuit inputs and replay the v8 coherent-bin method."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys

here = Path(__file__).resolve().parent
ref = here.parents[1] / 'v8/rf-chain'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('run', type=Path)
parser.add_argument('rcx', type=Path)
args = parser.parse_args()
rx = args.rcx / 'rx'


def digest(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(ok, name):
    if not ok:
        raise ValueError(str(name))


def load(path):
    return json.loads(path.read_text())


def replay(path):
    return json.loads(subprocess.check_output([sys.executable, ref/'rx_metrics.py', path]))


models = load(here/'rx-bench-inputs.json')
for name, expected in models.items():
    verify(digest(Path(name)) == expected, name)
base = Path('/tmp/v8b-rf8/routed-rx')
verify(digest(rx/'lna_extpr.spice') == models[str(base/'lna_extpr.spice')], 'LNA')
rc = load(args.rcx/'rx-loads.json')
verify(digest(args.run/'route/routed.def') == rc['routed_def_sha256'], 'DEF')
verify(digest(args.rcx/'top_max.spef') == rc['spef_sha256'], 'SPEF')
verify(len(rc['loads']) == 12, 'load count')
strict = load(args.run/'strict.json')
verify(strict['passed'] and strict['candidate_def_sha256'] == rc['routed_def_sha256'], 'gate')
archived = ref/'rx-waveforms'
manifest = load(archived/'sha256.json')
inputs = {}
changes = {}
for level in (-36, -30, -24):
    stem = f'rx{level}'
    original = (base/(stem+'.sp')).read_text()
    src = original
    for tag, field, scale in [('R', 'series_ohm', 1), ('Ca', 'total_shunt_fF', 0.5e-15),
                              ('Cb', 'total_shunt_fF', 0.5e-15)]:
        for net, load_value in rc['loads'].items():
            pattern = rf'^({tag}_{re.escape(net)}\s+\S+\s+\S+\s+)(\S+)$'
            match, = re.finditer(pattern, src, re.M)
            val = load_value[field] * scale
            if tag == 'R':
                pair = [float(match[2]), val]
                verify(net not in changes or changes[net]['series_ohm'] == pair, net)
                changes[net] = dict(series_ohm=pair, protected=net in strict['metrics_v8_candidate'])
            src = src[:match.start(2)] + str(val) + src[match.end(2):]
    verify(src == (rx/(stem+'.sp')).read_text(), stem+' deck')
    amp, = re.findall(r'^Bs s 0 V=([\d.]+)\*', src, re.M)
    verify(math.isclose(10*math.log10(float(amp)**2/0.8), level), stem+' dBm')
    with gzip.open(archived/(stem+'.dat.gz'), 'rb') as f:
        verify(hashlib.file_digest(f, 'sha256').hexdigest() == manifest[stem], stem+' archive')
    inputs[stem] = {ext: digest(rx/(stem+'.'+ext)) for ext in ('sp','dat')}
old = replay(archived)
new = replay(rx)
fit = load(rx/'metrics.json')
comparison = {}
for key, row in new.items():
    verify(abs(row['im3_dBc'] - fit[key]['im3_dBc']) < .05, key+' fit disagreement')
    comparison[key] = dict(v8_dBc=old[key]['im3_dBc'], v9_dBc=row['im3_dBc'],
                           v9_fit_dBc=fit[key]['im3_dBc'],
                           fund_change_dB=20*math.log10(row['fund_Vpk']/old[key]['fund_Vpk']),
                           slopes=row.get('slope_dB_per_input_dB'))
print(json.dumps(dict(scope='TT, 2.400 GHz ideal sinusoidal LO, 2.404 and 2.406 GHz inputs. Raw bins include background. No IIP3 qualification.',
                      gds_sha256=digest(args.run/'chip/pt_chip_top.gds'),
                      def_sha256=rc['routed_def_sha256'], spef_sha256=rc['spef_sha256'],
                      model_manifest_sha256=digest(here/'rx-bench-inputs.json'),
                      inputs=inputs, v8_v9_pi_model=changes, comparison=comparison),
                 allow_nan=False, indent=2))
