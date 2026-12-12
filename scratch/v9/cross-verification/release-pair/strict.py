"""Check the zero-increase gate against both release DEF pairs."""
from pathlib import Path
import subprocess
import sys
import json

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[3] / 'projects/programmable_transceiver_platform/integration/release'))
import route_regress as routes

if not __debug__:
    raise RuntimeError('Enable assertions')
for chip, count in [('rf', 27), ('wired', 15)]:
    report = json.loads((here / f'strict-{chip}.json').read_text())
    assert report['passed'] and not report['failures'] and not report['unreached_pins']
    metrics = report['metrics_v8_candidate']
    limits = routes.GATE.parent.parent / 'chips' / chip / 'route_rc_ratchet_v2.txt'
    nets = {row.split()[2] for line in limits.read_text().splitlines()
            if (row := line.partition('#')[0].strip())}
    assert len(metrics) == count and metrics.keys() == nets
    assert routes.source_run(here / chip)[1] == report['candidate_def_sha256']
    for name, values in metrics.items():
        assert set(values) == set(routes.METRICS)
        for old, new in values.values():
            assert 0 <= new <= old, (name, old, new)
        if chip == 'rf' or name.startswith(('TX_', 'HSRX_')):
            assert values['m1_um'][1] == values['single_cut'][1] == 0
        else:
            assert all(a == b for a,b in values.values())
    if len(sys.argv) > 1:
        release = Path(sys.argv[1]) / ('pt_' + chip)
        run, sha = routes.source_run(release / 'v9')
        assert sha == report['candidate_def_sha256']
        replay = here.parents[1] / 'rf-placement/strict_routes.py'
        result = subprocess.check_output([sys.executable, str(replay), chip,
                                          str(release / 'v8'), run])
        assert json.loads(result) == report, chip
    print(chip, count, 'protected nets, no increases')
