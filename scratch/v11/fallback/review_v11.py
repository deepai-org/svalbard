"""Verify immutable v9 bundle records and render v11 observations separately."""
from pathlib import Path
import hashlib,argparse,subprocess,sys,re
here=Path(__file__).resolve().parent
prior=here.parents[1]/'v10/fallback'
sys.path.insert(0,str(prior))
import review
project=review.project
base='8302a47d7dbbc81ecacc52209e1958c75d67727b'
def frozen(name):
    return subprocess.check_output(['git','-C',str(prior),'show',base+':scratch/v10/fallback/'+name])
def records(text):
    result={}
    for tag,body in re.findall(r'^## (pt_(?:rf|wired)-v9)\n(.*?)(?=^## |\Z)',text,re.M|re.S):
        if tag in result:raise ValueError('duplicate bundle')
        rows=re.findall(r'^\| ([\w.-]+) \| `([0-9a-f]{64})` \|$',body,re.M)
        if len(rows)!=10 or len(dict(rows))!=10:raise ValueError('incomplete bundle inventory')
        result[tag]=dict(rows)
    if set(result)!={'pt_rf-v9','pt_wired-v9'}:raise ValueError('missing bundle')
    return result
def compare(data):
    if records(data)!=records(frozen('SUPPLEMENT.md').decode()):raise ValueError('v9 bundle bytes changed')
def evidence():
    # Bind relative path as well as contents, in the byte order used by Git.
    files=subprocess.check_output(['git','ls-files','-z','--','.',':(exclude)fallback'],cwd=here.parent).split(b'\0')
    assert files[-1]==b'' and len(files)>1
    rows=[]
    for name in files[:-1]:
        p=here.parent/name.decode()
        if not p.is_file() or p.is_symlink():raise ValueError('bad evidence file '+str(p))
        rows.append(review.sha(p).encode()+b'  '+name+b'\n')
    return len(rows),hashlib.sha256(b''.join(rows)).hexdigest()
def render(root):
    if frozen('review.py')!=(prior/'review.py').read_bytes():raise ValueError('v10 verifier changed')
    report=review.check(root)
    compare(report)
    if report.count('0 absent from the current list.')!=2:raise ValueError('review removed errata')
    marker='For a standalone download,'
    if report.count(marker)!=1:raise ValueError('unexpected report layout')
    paths=[project/'spec'/name for name in ('v11-plan.md','v11-history-review-B.md','observation.md','bring-up.md','risk-register.md')]
    paths.extend([here.parent/'rf/README.md',here.parent/'rf/evidence/power/metrics.json',here.parent/'rf/evidence/spi-obs.json'])
    paths.extend([review.release/('notes-'+chip+'.md') for chip in review.pins])
    paths.extend([here.parent/'ring/README.md',here.parent/'peer/README.md'])
    count,digest=evidence()
    links=[f'| v11 evidence index ({count} tracked files outside fallback) | `{digest}` |']
    for p in paths:
        rel=p.relative_to(here.parents[2])
        links.append(f'| [{rel}](../../../{rel}) | `{review.sha(p)}` |')
    return (here/'scope.md').read_text().rstrip()+'\n\n| Reference | SHA-256 |\n|---|---|\n'+'\n'.join(links)+'\n\n'+report[report.index(marker):]
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release_root',type=Path)
    parser.add_argument('--render',action='store_true')
    args=parser.parse_args()
    result=render(args.release_root)
    if args.render:sys.stdout.write(result)
    elif result!=(here/'SUPPLEMENT.md').read_text():raise ValueError('v11 supplement drift')
    else:print('Verified immutable v9 records and current supplement for both chips')
