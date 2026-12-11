"""Regenerate boot decks, verify actual solver settings and replay waveform checks."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from check_k4 import digest, require, waveform

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('chip', choices=('rf', 'wired'))
for name in ('run', 'spef', 'decks'):
    parser.add_argument(name, type=Path)
parser.add_argument('--tt-only', action='store_true')
a = parser.parse_args()
bp = Path(__file__).resolve().parents[3] / 'projects/programmable_transceiver_platform/verification/bootpath'
ladder, = re.findall("^LADDER='([^']+)'", (bp/'run_deck.sh').read_text(), re.M)
d = a.decks
corners = ('tt',) if a.tt_only else ('tt', 'ss', 'ff')
cases = [s for c in corners for s in (f'spi_{c}', f'spi_{c}_aggr', f'powerup_{c}')]
report = dict(chip=a.chip, corners=corners, waveforms={})
inputs = [a.run/'route/routed.def', a.run/'chip/pt_chip_top.gds', bp/'gen.py', bp/'run_deck.sh',
          bp/'analyze.py', bp/'models/por/layout_pex.spice', d/'pads.spice',
          a.spef/'top_min.spef', a.spef/'top_max.spef']
report['inputs'] = {str(p): digest(p) for p in inputs}
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    subprocess.run([sys.executable, bp/'gen.py', a.chip, a.run, a.spef, t],
                   stdout=subprocess.DEVNULL, check=True)
    require(digest(t/'pads.spice') == digest(d/'pads.spice'), 'pad model mismatch')
    for case in cases:
        source = (t/(case+'.spice')).read_text()
        require(source == (d/(case+'.spice')).read_text(), case+' generated deck')
        actual = d/(case+'.run.spice')
        body, control = actual.read_text().split('.save ')
        info = waveform(actual)
        log = (d/(case+'.log')).read_text()
        require('ngspice-exit 0' in log, case+' exit')
        if body != source:
            changed, count = re.subn(r'^\.option .*$', ladder, source, flags=re.M)
            require(count == 1 and body == changed, case+' unauthorized deck difference')
            prior = d.parent/'ladder'/(case+'.default.log')
            require(prior.stat().st_size > 0, case+' missing original log')
            info.update(solver='ladder', original_log=digest(prior))
        else:
            info.update(solver='default')
        wave = d/(case+'.txt')
        info.update(deck=digest(actual), waveform=digest(wave), log=digest(d/(case+'.log')))
        report['waveforms'][case] = info
        (t/wave.name).symlink_to(wave.resolve())
    cmd = [sys.executable, bp/'analyze.py', t]
    if a.tt_only:
        cmd.append('--partial')
    subprocess.run(cmd, check=True, stdout=sys.stderr)
    results = json.loads((t/'results.json').read_text())
    require(set(results) == set(cases), 'incomplete analysis')
    report['analysis'] = results
require(all(digest(p) == report['inputs'][str(p)] for p in inputs), 'inputs changed during audit')
print(json.dumps(report, indent=2, allow_nan=False))
