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

def release_checks(d,chip,pin):
    source=(d/'source.txt').read_text()
    pdk='18519922fbe66f4bb44388c662ab9bb1daa19f53'
    version=f'precheck gf180mcu-precheck 1.8.3 (f4fd988) PDK 18519922 LibreLane 3.1.0rc1 PDK_COMMIT ?= {pdk}'
    if version not in source.splitlines():raise ValueError('unexpected precheck or PDK')
    raw,=re.findall(r'^run:chip/pt_chip_top.gds ([0-9a-f]{64})$',source,re.M)
    sign=json.loads((d/'signoff.json').read_text())
    if sign['chip']!='pt_'+chip or sign['gds_sha256']!=raw:raise ValueError('signoff input mismatch')
    if sign['all'] is not True or sign['pass_'] is not True or sign['collect_only'] is not False:
        raise ValueError('signoff incomplete')
    gates='check_top drt macro_supply check_conn lvs_name padsup cup shortcheck grid_conn chip_smoke density_filled antenna drc_main lvs_bb'.split()
    expected={**dict.fromkeys(gates,'pass'),'density':'info'}
    if len(sign['checks'])!=len(expected) or {x['check']:x['status'] for x in sign['checks']}!=expected:
        raise ValueError('signoff gate set or result changed')
    flags=[v for x in sign['checks'] for v in x['gates'].values()]
    if len(flags)!={'rf':39,'wired':27}[chip] or any(v is not True for v in flags):
        raise ValueError('signoff detail changed')
    pre=json.loads((d/'summary.json').read_text())
    if pre['completed'] is not True or pre['exit_code']!=0 or pre['input_sha256']!=pin:
        raise ValueError('precheck failed or input mismatch')
    steps='klayout-readlayout klayout-checktoplevel klayout-checksize klayout-checkpadmask klayout-generateid klayout-render klayout-density checker-klayoutdensity klayout-zeroareapolygons checker-klayoutzeroareapolygons klayout-antenna checker-klayoutantenna magic-drc checker-magicdrc klayout-drc checker-klayoutdrc klayout-writelayout'.split()
    if [s['dir'] for s in pre['steps']]!=[f'{i:02}-{n}' for i,n in enumerate(steps,1)] or any(s['finished'] is not True for s in pre['steps']):
        raise ValueError('precheck steps incomplete')
    metrics='klayout__density_error__count klayout__zero_area_polygons__count klayout__antenna_error__count magic__drc_error__count klayout__drc_error__count'.split()
    if pre['metrics']!=dict.fromkeys(metrics,0):raise ValueError('precheck metrics changed')
    n={'wired':123,'rf':100}[chip]
    summary=f'Summary: pass 0, erratum {n}, retired 0, fail 0 (total {n} requirements; 188 block checks; chip_smoke (layout) pass).'
    if summary not in (d/'LEDGER.md').read_text().splitlines():raise ValueError('released ledger changed')
    return [f'All 14 mandatory sign-off checks passed with {len(flags)} recorded gate flags true. Unfilled density was informational. The recorded run GDS SHA-256 is `{raw}`.',
            'Precheck 1.8.3 (PDK 18519922) completed all 17 steps on the release GDS below.',
            'Density, zero-area polygons, antenna and both DRC error counts were zero.',
            f'The original ledger lists all {n} requirements as errata and zero as passed. Layout smoke passed.','']

def check(root):
    lines=['# v10 review of signed-off v9 fallback files','',
           'Use this supplement with the original ERRATA.md and LEDGER.md in each bundle.',
           'The tables show the register changes. Use the linked updated bring-up notes alongside the original files.',
           'The note hashes cover the full files, including changes outside the register. Performance gates require separate review.',
           'No v10 geometry or promotion is implied.','',
           '## Open electrical gates','',
           '| Chip | Gate | Status | Evidence limit |','|---|---|---|---|',
           '| Both | TIM-04 | Open | SPI request sequencing reproduced. Sustained regulated startup, correct division and restart remain unproven. |',
           '| Wired | TIM-13 | Open | The v9 stage spread of 36.8 ps exceeds the 20 ps target. |',
           '| Wired | WRX-01 | Open | No passing startup for a new recovery run. The v9 comparison had 304 PRBS7 mismatches in 2,092 bits. |',
           '| RF | LO-05 and XT-08 | Open | All eight buffered mixer paths missed the sampled off limit with the upper tone. Leakage and board drive remain unqualified. |',
           '| RF | R3 | Open | Direct ADC injection with an ideal clock cannot establish at least 4 ENOB through the DAC loopback. |',
           '| RF | R5 | Open | Separate mixer, filter and converter traces cannot establish reception through the connected chain with its actual clock. |','',
           'For a standalone download, use the accompanying files by name. Relative links refer to the repository checkout.','',
           f'[Risk register](../../../projects/programmable_transceiver_platform/spec/risk-register.md) with SHA-256 `{sha(project/"spec/risk-register.md")}`.','',
           '[Bring-up procedure](../../../projects/programmable_transceiver_platform/spec/bring-up.md)',
           f'with SHA-256 `{sha(project/"spec/bring-up.md")}`.','']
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
        lines+=['## '+tag,'',f'[Updated {chip} bring-up notes]({link})','',*release_checks(d,chip,pin),
                '| File | SHA-256 |','|---|---|',f'| {notes.name} (supplement) | `{sha(notes)}` |']
        for name in ['pt_chip_top.gds','ERRATA.md','LEDGER.md','source.txt','signoff.json','summary.json','precheck.log','precheck_out.oas','lvs.json','route_regress.json']:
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
