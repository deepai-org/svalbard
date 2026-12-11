"""Compare terminal, model and geometry tuples independently of RC node numbering."""
from collections import Counter
from pathlib import Path
import re, json, hashlib, sys

here = Path(__file__).resolve().parent
ref = Path(sys.argv[1])/'analog/timing/generated/pll_ring.rc.spice'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    lines = path.read_text().splitlines()
    pins, = [line.split()[2:] for line in lines if line.lower().startswith('.subckt ')]
    def base(s):
        return re.sub(r'\.t\d+$', '', s).removeprefix('pt_pll_ring__')
    mos = Counter()
    for line in lines:
        if line.startswith('X') and 'fet_03v3' in line:
            fields = line.split()
            mos[tuple(map(base, fields[1:6]+fields[-2:]))] += 1
    return pins, mos


assert digest(ref) == '54eaa5c8ce69ba5291230e4ed63af854954ca8f260088cc99acecb9680f4f67f'
pins, original = read(ref)
clamp = ('XRING.N1', 'XRING.P1', 'VSS', 'VSS', 'nfet_03v3', 'w=0.5u', 'l=0.28u')
assert sum(original.values()) == 783 and original[clamp] == 1
result = dict(reference=digest(ref), removed=clamp)
for version, source in [('old', 'cb629576'), ('new', 'c5bf0dfa')]:
    root = here/version/'rcx'
    model = root/'pt_pll_ring.rc.spice'
    report = json.loads((root/'rcx.json').read_text())
    assert report['gds_sha256'].startswith(source)
    for chip in ('rf', 'wired'):
        for stage in ('raw', 'filled'):
            assert report['gds_sha256'] == json.loads((here/f'{chip}-{stage}.json').read_text())['sha256'][int(version=='new')]
    assert report['ports_match_ref'] and report['supplies_resisted']
    assert report['ground_c_check']['max_rel_err'] == 0
    assert report['fixcap']['coupling_pairs_without_node'] == 0
    assert report['coverage_routed'] == dict(nets=238, with_r=236, without_r=[[190.5,'XFT.VPBF'],[5.0,'a_22712_n10260']])
    order, devices = read(model)
    assert pins == order
    assert devices == (original if version == 'old' else original - Counter([clamp]))
    result[version] = dict(sha256=digest(model), mos=sum(devices.values()), pins=len(order), rcx=report)
print(json.dumps(result, indent=2))
