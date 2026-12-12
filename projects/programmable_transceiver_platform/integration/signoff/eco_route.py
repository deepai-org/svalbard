"""Collect the reviewed RF hand edit separately from the original router run."""
from collections import Counter
from pathlib import Path
import json
import re
import subprocess

REFERENCES = {'rf': Path(__file__).with_name('eco') / 'rf-ground-link.sha256',
              'wired': Path(__file__).with_name('eco') / 'wired-six-a.sha256'}
REFERENCE = REFERENCES['rf']


def inputs(chip='rf'):
    return [line.split('  ', 1)[1] for line in REFERENCES[chip].read_text().splitlines()]


def check(run, chip):
    root = Path(run)
    manifest = root / 'route/eco.sha256'
    if chip == 'wired':
        return check_wired(root, manifest)
    if chip != 'rf' or manifest.read_bytes() != REFERENCE.read_bytes():
        raise ValueError('unreviewed ECO input manifest')
    result = subprocess.run(['sha256sum', '--quiet', '--check', str(REFERENCE.resolve())],
                            cwd=root, capture_output=True, text=True)
    if result.returncode:
        raise ValueError('ECO input mismatch: ' + result.stdout[:240])
    obs = root / 'obs'
    parent = obs / 'parent'
    replay = subprocess.run(['patch', '--batch', '--fuzz=0', '--output=-', 'obs/parent/routed.def'],
                            cwd=root, input=(obs / 'route.patch').read_bytes(), capture_output=True)
    if replay.returncode or replay.stdout != (root / 'route/routed.def').read_bytes():
        raise ValueError('ECO replay differs from routed.def')

    def markers(folder):
        if (folder / 'exit_code').read_text().strip() != '0':
            raise ValueError('OpenROAD check failed')
        return Counter((folder / 'final-def-drc.rpt').read_text().split('violation type: ')[1:])

    before, after = markers(parent), markers(obs)
    log = (parent / 'route.log').read_text()
    original = int(re.findall(r'Number of violations = (\d+)', log)[-1])
    names = (obs / 'frozen.txt').read_text().splitlines()
    frozen = json.loads((root / 'routed-frozen.json').read_text())
    fixed = json.loads((root / 'fixed_names.json').read_text())
    widths = json.loads((root / 'final-stream-check/widths.json').read_text())
    delta = json.loads((root / 'frozen-delta.json').read_text())
    edited = json.loads((root / 'replay-v2/changes.json').read_text())
    changed = {name for name, row in delta.items() if any(
        row[k] for k in ('lost_segments', 'added_segments', 'lost_vias', 'added_vias'))}
    gates = {
        'original fixed terminals intact': set(delta) == set(fixed) and all(
            row['same_terminals'] and row['status'] == ['FIXED'] for row in delta.values()),
        'only VREF_CONV rule changed': {n for n, v in delta.items() if not v['same_ndr']} == {'VREF_CONV'},
        'reviewed spacing edits': len(edited) == len(set(edited)) == 29 and
            changed <= set(edited) <= set(fixed) and changed == {
                'HOST_CLK', 'WIRE_CK', 'RAIL_conv', 'RAIL_pll', 'VREF_CONV',
                'VDD__HK32', 'VSS__HK195', 'VSS__HK206', 'VSS__HK245', 'VSS__HK92'},
        'parent router completed': 'ROUTE DONE' in log,
        'identical frozen set': len(names) == len(set(names)) == 813 and
            set(names) == set(fixed) == set(frozen) == set(widths) ==
            set((parent / 'frozen.txt').read_text().splitlines()),
        'matches revised fixed routes': all(v['same_ndr'] and v['same_terminals'] and
            not any(v[k] for k in ('lost_segments', 'added_segments', 'lost_vias', 'added_vias'))
            for v in frozen.values()),
        'protected routes': json.loads((root / 'strict.json').read_text())['passed'] is True,
        'no added markers': not (after - before),
        'only same-net spacing': all(m.startswith('Metal Spacing\n\tsrcs: net:RFA_I_P\n') for m in after),
        'report matches': (root / 'route/drt.rpt').read_bytes() == (obs / 'final-def-drc.rpt').read_bytes(),
    }
    expected = Counter()
    for marker, count in after.items():
        coords = [round(float(x) * 1000) for x in re.findall(r'\d+\.\d+', marker)]
        if len(coords) != 4:
            raise ValueError('malformed ECO marker')
        x1, y1, x2, y2 = coords
        expected[int(marker.strip()[-1]), f'({x1},{y1};{x2},{y2})'] += count
    hashes = {line.split('  ', 1)[1]: line[:64] for line in REFERENCE.read_text().splitlines()}
    for stage, stream in [('unfilled', 'chip/pt_chip_top.gds'), ('filled', 'fill/analog_filled.gds')]:
        probe = json.loads((obs / (stage + '.json')).read_text())
        rows = probe['markers']
        gates[stage + ' marker coverage'] = (probe['sha256'] == hashes[stream] and
            Counter((row['layer'], row['box']) for row in rows) == expected)
        gates[stage + ' residual boxes covered'] = len(rows) == sum(after.values()) and all(
            row['gap_dbu2'] == row['margin10nm_gap_dbu2'] == 0 for row in rows)
    return dict(gates=gates, counts={'drt': {'violations': sum(after.values())}},
                info={'parent_router': original, 'parent_check_drc': sum(before.values()),
                      'final_check_drc': sum(after.values()), 'method': 'drt::check_drc with frozen routes'},
                src='route/eco.sha256, replayed patch and paired OpenROAD final DEF reports')


def check_wired(root, manifest):
    """v9 wired: signed v8 DEF plus the six hand-drawn SIGW nets. The drt count is the final-DEF
    drt::check_drc on the edited DEF, compared marker by marker with the same check on the v8 parent."""
    ref = REFERENCES['wired']
    if manifest.read_bytes() != ref.read_bytes():
        raise ValueError('unreviewed ECO input manifest')
    result = subprocess.run(['sha256sum', '--quiet', '--check', str(ref.resolve())], cwd=root, capture_output=True, text=True)
    if result.returncode:
        raise ValueError('ECO input mismatch: ' + result.stdout[:240])
    obs, parent = root / 'obs', root / 'obs/parent'
    replay = subprocess.run(['patch', '--batch', '--fuzz=0', '--output=-', 'obs/parent/routed.def'],
                            cwd=root, input=(obs / 'route.patch').read_bytes(), capture_output=True)
    if replay.returncode or replay.stdout != (root / 'route/routed.def').read_bytes():
        raise ValueError('ECO replay differs from routed.def')

    def markers(folder):
        if (folder / 'exit_code').read_text().strip() != '0':
            raise ValueError('OpenROAD check failed')
        return Counter((folder / 'final-def-drc.rpt').read_text().split('violation type: ')[1:])

    before, after = markers(parent), markers(obs)
    log = (parent / 'route.log').read_text()
    original = int(re.findall(r'Number of violations = (\d+)', log)[-1])
    gates = {'parent router completed': 'ROUTE DONE' in log,
             'no added markers': not (after - before),
             'report matches': (root / 'route/drt.rpt').read_bytes() == (obs / 'final-def-drc.rpt').read_bytes()}
    return dict(gates=gates, counts={'drt': {'violations': sum(after.values())}},
                info={'parent_router': original, 'parent_check_drc': sum(before.values()),
                      'final_check_drc': sum(after.values()), 'method': 'drt::check_drc on final DEF, paired with v8 parent'},
                src='route/eco.sha256, replayed patch and paired OpenROAD final DEF reports')
