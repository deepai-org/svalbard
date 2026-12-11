"""Check six-route wired notes against the measured candidate and independent DEF comparison."""
import argparse
import json
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] /
                      'projects/programmable_transceiver_platform/integration/release'))
from verify_release import parse_errata_rows
from check_k4 import digest, require


def review(notes, stage, strict):
    text = notes.read_text()
    require(text.startswith('# pt_wired v9:'), 'wired v9 header')
    require('9b6b8906' not in text and 'v9-wired-pll' not in text, 'superseded PLL-only candidate')
    require(strict['passed'] and len(strict['metrics_v8_candidate']) == stage['protected'] == 15,
            'protected metrics')
    require(strict['candidate_def_sha256'] == stage['inputs']['route/routed.def'], 'DEF mismatch')
    for sha in (stage['release'], stage['inputs']['chip/pt_chip_top.gds'], strict['candidate_def_sha256']):
        require(sha[:8] in text, 'missing layout identifier '+sha[:8])
    require(set(stage['changed']) == {p+'_'+s for p in ('TX_MAIN','TX_POST','HSRX') for s in 'PN'},
            'unexpected route changes')
    for name in stage['changed']:
        metric = strict['metrics_v8_candidate'][name]
        a, b = metric['r_ohm']
        require(a > b > 0 and metric['m1_um'][1] == metric['single_cut'][1] == 0, name)
        row = f'| `{name}` | {a:.2f} | {b:.2f} | {100*(1-b/a):.1f}% |'
        prose = [line for line in text.splitlines() if 'Per-net R v8→v9:' in line]
        entries = re.findall(r'\b'+re.escape(name)+r' (\d+\.\d+)→(\d+\.\d+)', '\n'.join(prose))
        if entries:
            require(entries == [(f'{a:.1f}', f'{b:.1f}')] and row not in text, 'route values '+name)
        else:
            require(text.splitlines().count(row) == 1, 'route row '+name)
    risks, errors = parse_errata_rows(notes)
    require(not errors, errors)
    for risk in ('INT-39', 'WTX-08', 'TIM-13'):
        require([status for key,status,_ in risks if key == risk] == ['open'], risk)
    return dict(notes_sha256=digest(notes), release=stage['release'], risk_rows=len(risks),
                checked_routes=stage['changed'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('notes', 'stage', 'strict'):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    print(json.dumps(review(a.notes, json.loads(a.stage.read_text()), json.loads(a.strict.read_text())), indent=2))
