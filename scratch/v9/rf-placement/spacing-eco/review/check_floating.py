"""Require a clean positive K5 extraction as well as both detected seeds."""
import json
import sys
from pathlib import Path


def check(report, blocks):
    t = report['top']
    assert t['bound'] == t['ref_instances'] == t['manifest_instances'] == 263
    for key in ('UNBOUND', 'UNKNOWN', 'PIN_OPEN', 'SPLIT', 'SINGLE', 'UNDRIVEN', 'FLOAT_INPUT'):
        assert t[key] == [], key
    b = report['blocks']
    assert not (b['errors'] or b['skipped'] or b['FLOAT'])
    assert len(blocks) == b['cells'] == 77
    assert sum(cell['mos'] for cell in blocks.values()) == b['mos'] == 806199
    disputed = {}
    for name, cell in blocks.items():
        assert cell['cell'] == name and 'error' not in cell
        if cell['float']:
            assert cell['confirmed'] is False and cell['magic']['float'] == []
            assert cell['magic']['mos'] == cell['mos']
            disputed[name] = cell['float']
    assert b['KLAYOUT_ONLY'] == disputed
    neg = report['neg_top']
    assert neg['caught'] and 'PIN_OPEN' in neg['reported_as']
    assert report['neg_block']['caught']
    return dict(bound=t['bound'], cells=b['cells'], mos=b['mos'], second_extract=list(sorted(disputed)))


def read(folder):
    assert (folder/'execution.exit').read_text().strip() == '0'
    report = json.loads((folder/'k5.json').read_text())
    blocks = {p.name[:-8]: json.loads(p.read_text()) for p in (folder/'blocks').glob('*.k5.json')}
    return report, blocks


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    print(json.dumps(check(*read(Path(sys.argv[1]))), indent=2))
