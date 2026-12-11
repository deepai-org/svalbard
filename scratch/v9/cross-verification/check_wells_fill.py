"""Bind K8 and K10 positives and fault controls to one private release."""
import argparse
import json
from pathlib import Path
from check_k4 import digest, require

LAYERS = {'COMP', 'Poly2', *(f'Metal{i}' for i in range(1, 6))}


def manifest(file, required, cwd=None):
    rows = {}
    for line in file.read_text().splitlines():
        sha, name = line.split('  ', 1)
        path = ((cwd or file.parent)/name).resolve()
        require(path not in rows and digest(path) == sha, name)
        rows[path] = sha
    require({p.resolve() for p in required} <= rows.keys(), str(file))
    return rows


def wells(chip, run, reports):
    require(set(reports) == {'none', 'spice_wrong_bulk', 'gds_drop_ntap'}, 'K8 cases')
    baseline = reports['none']['counts']
    for mode, obj in reports.items():
        defect = obj['seed_defect']
        clean = mode == 'none'
        require(obj['chip'] == chip and Path(obj['run_dir']).resolve() == run, 'K8 source')
        require(defect['mode'] == mode and defect['applied'] is (not clean), 'K8 injection')
        require(obj['pass_'] is clean and len(obj['p0_findings']) == int(not clean), 'K8 status')
        counts = obj['counts']
        require(counts['spice_blocks_scanned'] == 53 and counts['wellmerge_findings'] == 0, 'coverage')
        require(counts['spice_mos_scanned'] == {'rf': 43836, 'wired': 21992}[chip]
                + int(mode == 'spice_wrong_bulk'), 'K8 transistor count')
        for key in ('gds_cells_scanned', 'gds_nwell_total', 'gds_nwell_active_total',
                    'gds_lvpwell_total', 'gds_pad_cells_checked'):
            require(counts[key] == baseline[key] > 0, key)
        if not clean:
            item, = obj['p0_findings']
            if mode == 'spice_wrong_bulk':
                require(item['kind'] == 'wrong_domain_5v_pmos_bulk' and item['master'] == 'pad_refpad'
                        and item['subckt'] == 'K8_SEED' and item['bulk'] == 'DVDD', 'bulk fault')
            else:
                require(item['kind'] == 'untapped_active_nwell' and item['cell']
                        == defect['seeded_cell'] and item['count'] > 0, 'tap fault')
    return baseline


def fill(real, seeded, gds):
    for obj, injected in ((real, 0), (seeded, 1)):
        require(Path(obj['gds']).resolve() == gds.resolve(), 'K10 source')
        require(obj['seeded'] == ({'Metal1': 1, 'pad': 1, 'boxes': 1} if injected else {}), 'K10 seeds')
        require(obj['fail'] == 3*injected and obj['in_boxes'] == obj['in_pad'] == injected, 'K10 status')
        for name, target in [('touch', 'Metal1'), ('in_pad_per_layer', 'Metal3')]:
            require(obj[name] == {k: injected*int(k == target) for k in LAYERS}, name)
        require(set(obj['dummies']) == LAYERS and min(obj['dummies'].values()) > 0, 'K10 layers')
    for key in LAYERS:
        require(seeded['dummies'][key] - real['dummies'][key] == int(key in {'Metal1','Metal2','Metal3'}),
                'K10 dummy delta ' + key)
    return dict(dummies=sum(real['dummies'].values()), block_dummies_in_boxes=real['in_boxes_block'])


def audit(chip, run, root, bundle):
    k = root/'k8-full'
    f = root/'k10'/chip
    raw = run/'chip/pt_chip_top.gds'
    gds = f/'analog_filled.gds'
    source = bundle/'source.txt'
    lines = source.read_text().splitlines()
    for key, value in [('chip ', 'pt_'+chip), ('run:chip/pt_chip_top.gds ', digest(raw)),
                       ('run:route/routed.def ', digest(run/'route/routed.def')),
                       ('run:chip/manifest.json ', digest(run/'chip/manifest.json'))]:
        require([s for s in lines if s.startswith(key)] == [key+value], key)
    require(digest(gds) == digest(bundle/'pt_chip_top.gds'), 'filled stream')
    paths = {s:k/f'{chip}-{s}.json' for s in ('none', 'spice_wrong_bulk', 'gds_drop_ntap')}
    base = Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration'
    manifest(k/f'{chip}-results.sha256', [*paths.values(), k/f'{chip}.sha256'])
    manifest(k/f'{chip}.sha256', [raw, run/'wellmerge.json', base/'killers/run_k8.py',
             base/'chips/check_top.py', base/'chips/masters.txt', base/'chips'/chip/'chip.conn'])
    # K10 manifests are emitted relative to the two-chip working directory.
    manifest(f/'results.sha256', [f/'inputs.sha256', f/'real.json', f/'seeded.json'], f.parent)
    manifest(f/'inputs.sha256', [gds, f/'analog_ko.json', f/'analog_stripped.assert.json',
             base/'signoff/fill/fill_short_check.py'], f.parent)
    read = lambda path: json.loads(path.read_text())
    strip = read(f/'analog_stripped.assert.json')
    require(strip['stripped'] and strip['total'] == 0 and strip['boxes']
            == len(read(f/'analog_ko.json')['boxes']) > 0, 'keepouts')
    return dict(chip=chip, raw=digest(raw), filled=digest(gds), source=digest(source),
                K8=wells(chip, run, {s:read(p) for s,p in paths.items()}),
                K10=fill(read(f/'real.json'), read(f/'seeded.json'), gds),
                results_sha256=[digest(k/f'{chip}-results.sha256'), digest(f/'results.sha256')])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('chip', choices=['rf','wired'])
    for field in ('run','root','bundle'):
        p.add_argument(field, type=Path)
    a = p.parse_args()
    print(json.dumps(audit(a.chip, a.run.resolve(), a.root.resolve(), a.bundle.resolve()), indent=2))
