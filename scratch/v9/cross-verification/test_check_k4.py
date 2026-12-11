"""Run against the first fresh K4 drive case and both v9 candidate trees."""
from pathlib import Path
import shutil
import tempfile
import sys
from check_k4 import bind, digest, waveform


def rejects(func, *args):
    try:
        func(*args)
    except ValueError:
        return
    raise AssertionError('accepted invalid evidence')


root = Path(sys.argv[1])
with tempfile.TemporaryDirectory() as temp:
    t = Path(temp)
    for src in (root / 'first-pass/decks').glob('int34_drive_rf_ss.*'):
        shutil.copyfile(src, t / src.name)
    deck = t / 'int34_drive_rf_ss.run.spice'
    text = t / 'int34_drive_rf_ss.txt'
    good = text.read_text()
    waveform(deck)
    for change in ('\n'.join(good.splitlines()[:-1]), good.replace('v(vdd)', 'v(wrong)'),
                   good.replace('0.0000000e+00', 'NaN', 1)):
        text.write_text(change)
        rejects(waveform, deck)
    for chip in ('rf', 'wired'):
        path = root / chip
        seen = {rel: {'actual': digest(path / rel)}
                for rel in ('route/routed.def', 'chip/manifest.json', 'chip/pt_chip_top.gds')}
        lines = ['chip pt_' + chip] + ['run:' + r + ' ' + v['actual'] for r, v in seen.items()]
        record = t / 'fixture.txt'
        args = (record, path, chip, seen)
        record.write_text('\n'.join(lines))
        bind(*args)
        for bad in (lines[:-1], lines + lines[-1:], lines[:1] + ['run:route/routed.def ' + '0'*64] + lines[2:]):
            record.write_text('\n'.join(bad))
            rejects(bind, *args)
print('K4 audit controls passed, 3 waveform and 6 source-record failures rejected')
