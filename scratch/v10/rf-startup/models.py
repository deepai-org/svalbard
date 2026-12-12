"""Archive or independently check the four handoff extractions."""
import gzip, hashlib, json, re, sys
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[2]
cells = json.loads((here/'filled.json').read_text())['cells']
dest = here/'rcx'
archive = len(sys.argv)>1
if archive:
    src = Path(sys.argv[1])
    dest.mkdir(exist_ok=True)

def ports(text, top):
    line, = re.findall(r'^\.subckt\s+'+top+r'[ \t]+(.+)$', text.replace('\n+', ' '), re.M|re.I)
    return line.split()

for block in ('cdr','clockmux','pll_vreg2','prescale_hf'):
    cell = cells[block]
    top = cell['cell']
    name = top+'.rc.spice'
    manifest = dest/(block+'.json')
    model = dest/(name+'.gz')
    if archive:
        inputs = {}
        for line in (src/(block+'.sha256')).read_text().splitlines():
            sha, path = line.split()
            inputs[str(Path(path).relative_to(repo))] = sha
        data = (src/block/name).read_bytes()
        meta = dict(inputs=inputs,sha256=hashlib.sha256(data).hexdigest(),
                    report=json.loads((src/block/'rcx.json').read_text()))
    else:
        meta = json.loads(manifest.read_text())
        data = gzip.decompress(model.read_bytes())
    report = meta['report']
    assert report['gds_sha256']==cell['sha']==meta['inputs'][cell['gds']]
    assert report['top']==top and report['ground_c_check']['max_rel_err']==0
    assert hashlib.sha256(data).hexdigest()==meta['sha256']
    for path,sha in meta['inputs'].items():
        assert hashlib.sha256((repo/path).read_bytes()).hexdigest()==sha
    ref, = [repo/p for p in meta['inputs'] if p.endswith('.spice')]
    # rcx.py can pick an earlier primitive subckt. Check the named master only.
    assert ports(ref.read_text(),top)==ports(data.decode(),top)
    cov = report['coverage_routed']
    print(top, 'ordered pins match, nets with R',cov['with_r'],'/',cov['nets'])
    if archive:
        manifest.write_text(json.dumps(meta,indent=2)+'\n')
        model.write_bytes(gzip.compress(data,mtime=0))
