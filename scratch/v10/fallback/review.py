"""Check v9 artifacts and render the current risk-register delta without editing releases."""
import argparse,hashlib,json,re,subprocess,sys
from pathlib import Path

here=Path(__file__).resolve().parent
project=here.parents[2]/'projects/programmable_transceiver_platform'
release=project/'integration/release'
pins={'wired':'67dd90ed358ef922c1458919d703690c8a210e3614363bb5b87cb9808710c7a8',
      'rf':'93f0647b83e34f9ae1780d938258c97acc54cbb17207694a9805a412ab5be673'}

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def risks(text):
    result={}
    for line in text.splitlines():
        if not re.match(r'^\| \d+ \|',line):continue
        cols=re.split(r'(?<!\\)\|',line[1:-1])
        if len(cols)!=5:raise ValueError(line)
        name=cols[1].strip()
        if name in result:raise ValueError('duplicate '+name)
        result[name]=line
    if not result:raise ValueError('empty register')
    return result

def check(root):
    lines=['# v10 review of signed-off v9 fallback files','',
           'Use this supplement with the original ERRATA.md and LEDGER.md in each bundle.',
           'The tables show the register changes. Use the linked updated bring-up notes alongside the original files.',
           'The note hashes cover the full files, including changes outside the register. Performance gates require separate review.',
           'No v10 geometry or promotion is implied.','']
    for chip,pin in pins.items():
        d=root/('pt_'+chip)/'v9'
        tag='pt_'+chip+'-v9'
        desc=subprocess.check_output(['git','-C',str(project),'cat-file','tag',tag],text=True)
        if 'GDS '+pin not in desc or sha(d/'pt_chip_top.gds')!=pin:raise ValueError(tag+' GDS mismatch')
        if (d/'pt_chip_top.gds.sha256').read_text().split()!=[pin,'pt_chip_top.gds']:raise ValueError(tag+' checksum')
        old=risks((d/'ERRATA.md').read_text())
        if len(old)!={'wired':134,'rf':165}[chip]:raise ValueError(tag+' incomplete errata')
        new=risks(subprocess.check_output([sys.executable,'-B',str(release/'errata.py'),chip,'v9'],text=True))
        changed=[name for name,row in new.items() if old.get(name)!=row]
        removed=sorted(old.keys()-new.keys())
        notes=release/f'notes-{chip}.md'
        link=f'../../../projects/programmable_transceiver_platform/integration/release/{notes.name}'
        lines+=['## '+tag,'',f'[Updated {chip} bring-up notes]({link})','',
                '| File | SHA-256 |','|---|---|',f'| {notes.name} (supplement) | `{sha(notes)}` |']
        for name in ['pt_chip_top.gds','ERRATA.md','LEDGER.md','signoff.json','precheck.log','lvs.json','route_regress.json']:
            lines.append(f'| {name} | `{pin if name=="pt_chip_top.gds" else sha(d/name)}` |')
        lines+=['',f'{len(old)} released rows, {len(new)} current rows, {len(changed)} new or amended, {len(removed)} absent from the current list.','']
        if removed:lines+=['Review before removing any released erratum. '+', '.join(removed),'']
        if changed:lines+=['| Score | Risk | Status | Description | Mitigation |','|---|---|---|---|---|',*[new[n] for n in changed],'']
    return '\n'.join(lines)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('release_root',type=Path)
    p.add_argument('--render',action='store_true')
    args=p.parse_args()
    report=check(args.release_root)
    if args.render:sys.stdout.write(report)
    elif report!=(here/'SUPPLEMENT.md').read_text():sys.exit('Fallback files or register changed. Inspect --render output.')
    else:print('Both v9 GDS files and the published errata comparison match.')
