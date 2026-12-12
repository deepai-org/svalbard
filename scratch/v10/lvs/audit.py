"""Bind each raw by-name finding to a net-specific exception and an independent check."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
project = here.parents[2] / 'projects/programmable_transceiver_platform'
sys.path.insert(0, str(project / 'integration/assembly'))
import lvs_short_gate as gate

if not __debug__:
    raise RuntimeError('Enable assertions')


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def check(chip, bundle, baseline):
    def load(root, file):
        return json.loads((root / file).read_text())

    report = load(bundle, 'lvs.json')
    summary = load(bundle, 'signoff.json')
    checks = {row['check']: row for row in summary['checks']}
    for key in ('lvs_name', 'lvs_bb', 'grid_conn', 'shortcheck', 'macro_supply', 'padsup'):
        assert checks[key]['status'] == 'pass' and all(checks[key]['gates'].values()), key
    assert summary['chip'] == 'pt_' + chip and summary['pass_']
    source = (bundle / 'source.txt').read_text().splitlines()
    assert 'run:chip/pt_chip_top.gds ' + summary['gds_sha256'] in source
    assert report['findings'] == load(baseline, 'lvs.json')['findings']
    assert report['pass'] is False and report['klayout_compare'] is False
    by_name = report['by_name']
    rules = gate.allowed(chip)
    assert not gate.problems(report, rules)
    rows = {}
    used = {'alias': set(), 'wiring': set()}
    for item in report['findings']:
        n = item['net']
        assert n not in rows and item['pieces'] == 1 and item['untruncated']
        assert not item['not_connected'] and not item['pieces_members']
        aliases = sorted(item['shorted_to'])
        assert set(aliases) <= set(item['internal'])
        wiring = sorted(set(item['internal']) - set(aliases))
        assert len(wiring) + len(aliases) == len(item['internal'])
        for kind, members in [('alias', aliases), ('wiring', wiring)]:
            for m in members:
                used[kind].add((n, m))
                for bad_net in ('other', 'VSS' if n == 'VDD' else 'VDD'):
                    if (bad_net, m) in rules[kind]:
                        continue
                    fault = dict(net=bad_net, internal=[m], shorted_to=[m] if kind == 'alias' else [])
                    assert gate.problems(dict(by_name={}, findings=[fault]), rules)
        rows[n] = dict(pins=item['pins'], alias=aliases, wiring=wiring)
    assert used == rules
    assert len(rows) == by_name['internal'] + by_name['short+internal']
    assert sum(by_name.values()) == report['nets_with_bound_pins']
    assert len(rows) == (11 if chip == 'rf' else 8)
    return dict(raw=summary['gds_sha256'], lvs_sha256=sha(bundle/'lvs.json'),
                baseline_lvs_sha256=sha(baseline/'lvs.json'), signoff_sha256=sha(bundle/'signoff.json'),
                by_name=by_name, klayout_compare=report['klayout_compare'],
                klayout_counts=report['klayout_counts'], findings=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release', type=Path)
    args = parser.parse_args()
    results = {}
    for chip in ('wired', 'rf'):
        parent = args.release / ('pt_' + chip)
        results[chip] = check(chip, parent/'v9', parent/'v8')
        for version in range(2, 10):
            previous = json.loads((parent / f'v{version}' / 'lvs.json').read_text())
            assert not gate.problems(previous, gate.allowed(chip)), (chip, version)
    print(json.dumps(results, indent=2))
