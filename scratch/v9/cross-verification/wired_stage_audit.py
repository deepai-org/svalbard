"""Run from the RF work directory with peer evidence in ../memory-recovery and ./killers."""
from pathlib import Path
import argparse, hashlib, json, subprocess


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def load(path):
    return json.loads(path.read_text())


def require(value, message):
    if not value:
        raise ValueError(message)


p = argparse.ArgumentParser(description=__doc__)
p.add_argument('run', type=Path)
p.add_argument('stream', type=Path)
p.add_argument('--bundle', type=Path)
args = p.parse_args()
r = args.run
inputs = {file: sha(r/file) for file in ('chip/pt_chip_top.gds','route/routed.def','chip/manifest.json')}
report = load(r/'signoff/signoff.json')
require(report['pass_'] and report['all'] and not report['collect_only'] and
        report['gds_sha256']==inputs['chip/pt_chip_top.gds'], 'signoff identity')
expected = set('check_top drt macro_supply check_conn lvs_name padsup cup shortcheck grid_conn chip_smoke density density_filled antenna drc_main lvs_bb'.split())
checks = {c['check']: c for c in report['checks']}
require(len(report['checks'])==len(expected) and set(checks)==expected,'signoff coverage')
for name,c in checks.items():
    require(c['status']==('info' if name=='density' else 'pass') and not c['why'] and
            all(v is True for v in c['gates'].values()),name)
require(checks['drt']['counts']['drt']['violations']==10,'DRT comparison changed')
meta = Path('../memory-recovery')
strict = load(meta/'wired-c26a9a5c-independent.json')
delta = load(meta/'wired-c26a9a5c-net-delta.json')
require(inputs['route/routed.def']==strict['candidate_def_sha256']==delta['candidate_sha256'],'DEF identity')
require(strict['passed'] and not strict['failures'] and len(strict['metrics_v8_candidate'])==15,'protected scope')
require(delta['net_count']==1178 and delta['before_nets_identical'] and delta['after_nets_identical'] and
        set(delta['changed'])=={prefix+'_'+pol for prefix in ('HSRX','TX_MAIN','TX_POST') for pol in 'PN'},'net delta')
for net,m in strict['metrics_v8_candidate'].items():
    require(all(m[k][1] <= m[k][0] for k in ('m1_um','single_cut','r_ohm')), net)
    if net in delta['changed']:
        require(m['m1_um'][1]==0 and m['r_ohm'][1]<m['r_ohm'][0],net)
fill = load(Path('wired-fill-compare.json'))
require(fill['equivalent'] and fill['preview']['canonical_sha256']==fill['release']['canonical_sha256'] and
        fill['release']['sha256']==sha(args.stream) and fill['preview']['sha256']==sha(r/'fill/analog_filled.gds'),'fill identity')
binding = load(Path('killers/wired-binding/k1-none.json'))
require(binding['pass_'] and binding['gds_sha256']==inputs['chip/pt_chip_top.gds'] and
        binding['counts']['phys_bound_instances']==295 and binding['counts']['provider_pad_pins_verified']==462,'binding')
for stage in ['wired-binding','wired-k9-original']:
    folder = Path('killers')/stage
    require((folder/'completion.exit').read_text().strip()=='0',stage)
    subprocess.run(['sha256sum','--quiet','-c',folder/'inputs.sha256'],check=True)
for label,kinds in [('wired-binding',{'disconnect_c_pin':'open_missing_pin','unbind_provider_pad':'unbound_ref_instances','non_bond_single_pin':'non_bond_single_pin_net'}),
                    ('wired-k9-original',{'flip_output_oe':'pad_ctl_mismatch','swap_diff_pn':'diff_pn_mismatch','bad_por_bypass_pull':'pad_ctl_mismatch','island_en_tied_vdd':'isw_tied_on'})]:
    directory = Path('killers')/label
    prefix = 'k1-' if label == 'wired-binding' else ''
    for seed, expected in kinds.items():
        record = load(directory/(prefix+seed+'.json'))
        require(record['pass_'] is False and expected in [row['kind'] for row in record['p0_findings']], seed)
    require(load(directory/(prefix+'none.json'))['pass_'] is True,label+' clean case')
summary = dict(inputs=inputs,release=fill['release']['sha256'],checks={k:c['status'] for k,c in checks.items()},
               protected=15,changed=delta['changed'],bundle_checked=False)
if args.bundle:
    b=args.bundle
    lines=(b/'source.txt').read_text().splitlines()
    require([x for x in lines if x.startswith('run ')]==['run '+str(r)],'unexpected assembly run')
    for name,h in inputs.items():
        require([x for x in lines if x.startswith('run:'+name+' ')]==['run:'+name+' '+h],name)
    require(any(x.startswith('precheck gf180mcu-precheck 1.8.3 (f4fd988) PDK 18519922 ') for x in lines),'precheck version')
    require(sha(b/'pt_chip_top.gds')==summary['release'],'release bytes')
    for source,target in [('signoff/signoff.json','signoff.json'),('lvs/chip/lvs.json','lvs.json')]:
        require(sha(r/source)==sha(b/target),target)
    smoke=load(b/'chip_smoke-summary.json')
    require(smoke['gds_sha256']==report['gds_sha256'] and smoke['pass'] and smoke['selftest'] and
            smoke['netlist_sha256']==load(Path('transforms/wired-positive.json'))['extract']['before'],'release smoke')
    summary.update(bundle_checked=True,source_sha256=sha(b/'source.txt'))
print(json.dumps(summary,indent=2))
