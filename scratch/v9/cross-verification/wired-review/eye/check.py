"""Verify the private wired bundle delta against the owner's original release inventory."""
from pathlib import Path
import json
import hashlib
import sys

if not __debug__:
    raise RuntimeError("Assertions required")
root = Path(__file__).resolve().parent
physical = root.parent/'physical-read.json'
stage = None
if sys.argv[1:2]==['--stage']:
    stage = Path(sys.argv[2]).resolve()
    assert len(sys.argv)==3
    root = stage/'pt_wired/v9'
    sys.argv[1:] = [str(root)]
    ref = stage.name.rsplit('-',1)[-1]
    assert len(ref)==8 and int(ref,16)
    text = (root/'ERRATA.md').read_text()
    assert ref in text and ref in (root/'source.txt').read_text()
    assert '15 mismatches in 2,092 checked bits' in text
    assert '9.69–9.71 dB' in text and '0.11–0.36 dB' in text
elif sys.argv[1:2]==['--loop']:
    sys.argv.pop(1)
    root=root.parent/'loop'
    score=json.loads((root.parents[1]/'wired-front-end/loop-results/FL_tt/score.json').read_text())
    assert not score['bench_pass'] and score['recurrence_errors']==45 and score['bit_mismatches']==15
    text=(root/'ERRATA.md').read_text()
    assert '15 mismatches in 2,092 checked bits' in text and 'fda04eb4' in text
    assert 'fda04eb4' in (root/'source.txt').read_text()
assert len(sys.argv)<=2

reports = stage or root

def hashes(label):
    lines = (reports/f'{label}.sha256').read_text().splitlines()
    result = {line[68:]:line[:64] for line in lines}
    assert len(lines) == len(result) and all(line[64:68] == '  ./' for line in lines)
    return result

def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()

before, after = hashes('owner'), hashes('final')
assert before.keys() <= after.keys()
assert after.keys() - before.keys() == {'LEDGER.md', 'route_regress.json'}
assert {k for k in before if before[k] != after[k]} == {'source.txt', 'ERRATA.md'}
for key in ('LEDGER.md','route_regress.json','source.txt','ERRATA.md'):
    assert digest(root/key) == after[key]
assert digest(reports/'physical.json') == digest(physical)
binding = json.loads((reports/'binding.json').read_text())
notes = json.loads((reports/'notes.json').read_text())
report, ready = (reports/'verify.log').read_text().rsplit('READY:', 1)
report = json.loads(report)
assert report['ok'] and not report['errors']
assert ready.split()[-1] == report['sha256'] == binding['release'] == notes['release'] == after['pt_chip_top.gds']
assert binding['source_sha256'] == after['source.txt']
assert notes['notes_sha256'] == after['ERRATA.md']
assert notes['risk_rows'] == report['errata_rows'] == 134
assert notes['checked_routes'] == binding['changed'] and len(binding['changed']) == 6
assert '48.5 mV and 0.219 UI' in (root/'ERRATA.md').read_text()
regress = json.loads((root/'route_regress.json').read_text())
assert regress['ok'] and not regress['alarms'] and not regress['missing']
if len(sys.argv) == 2:
    bundle = Path(sys.argv[1])
    assert after == {str(p.relative_to(bundle)):digest(p) for p in bundle.rglob('*') if p.is_file()}
    print('Verified full bundle inventory')
print('Verified wired report delta', binding['release'])
