"""Audit both archived physical reports, optionally against live release directories."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
STEPS = """KLayout.ReadLayout KLayout.CheckTopLevel KLayout.CheckSize KLayout.CheckPadMask
KLayout.GenerateID KLayout.Render KLayout.Density Checker.KLayoutDensity
KLayout.ZeroAreaPolygons Checker.KLayoutZeroAreaPolygons KLayout.Antenna
Checker.KLayoutAntenna Magic.DRC Checker.MagicDRC KLayout.DRC Checker.KLayoutDRC
KLayout.WriteLayout""".split()
CHECKS = """check_top drt macro_supply check_conn lvs_name padsup cup shortcheck grid_conn
chip_smoke density density_filled antenna drc_main lvs_bb""".split()
METRICS = """klayout__density_error__count klayout__zero_area_polygons__count
klayout__antenna_error__count magic__drc_error__count klayout__drc_error__count""".split()


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def audit(chip, live):
    folder = ROOT / chip
    for line in (folder / 'SHA256SUMS').read_text().splitlines():
        sha, name = line.split()
        assert digest(folder / name) == sha, name
        if live:
            assert digest(live / name) == sha, live / name

    def read(name):
        return json.loads((folder / (name + '.json')).read_text())

    source = (folder / 'source.txt').read_text()
    assert 'gf180mcu-precheck 1.8.3 (f4fd988) PDK 18519922' in source
    sign = read('signoff')
    assert sign['chip'] == 'pt_' + chip and sign['pass_'] is True
    assert 'run:chip/pt_chip_top.gds ' + sign['gds_sha256'] in source
    assert [(c['check'], c['status']) for c in sign['checks']] == [
        (name, 'info' if name == 'density' else 'pass') for name in CHECKS]
    lvs = read('lvs')
    assert lvs['pass'] is False and lvs['klayout_compare'] is False
    assert len(lvs['findings']) == (11 if chip == 'rf' else 8)
    route = read('route_regress')
    assert route == dict(errors=[], alarms=[], waived=[], missing=[], reported=[], ok=True)
    if chip == 'rf':
        assert read('route-regress') == route

    summary = read('summary')
    assert summary['completed'] is True and summary['exit_code'] == 0
    assert [s['id'] for s in summary['steps']] == STEPS
    assert all(s['finished'] is True for s in summary['steps'])
    assert summary['metrics'] == dict.fromkeys(METRICS, 0)
    assert [s['metrics'] for s in summary['steps'] if s['metrics']] == [{m: 0} for m in METRICS]
    filled, name = (folder / 'pt_chip_top.gds.sha256').read_text().split()
    assert name == 'pt_chip_top.gds' and summary['input_sha256'] == filled
    if live:
        assert digest(live / name) == filled
    categories = {}
    for file in sorted(folder.glob('*.lyrdb.gz')):
        with gzip.open(file) as stream:
            root = ET.parse(stream).getroot()
        assert root.tag == 'report-database' and root.find('items') is not None
        assert not root.findall('.//item')
        categories[file.name[:2]] = [c.findtext('name') for c in root.findall('.//category')]
    assert {k: len(v) for k, v in categories.items()} == {
        '07': 1, '09': 52 if chip == 'rf' else 51, '11': 24, '13': 0, '15': 737}
    print(chip, filled, '17 steps, five empty reports, raw LVS findings', len(lvs['findings']))
    return categories


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run with assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    for chip in ('rf', 'wired'):
        parser.add_argument('--' + chip, type=Path)
    args = parser.parse_args()
    rf, wired = audit('rf', args.rf), audit('wired', args.wired)
    for key in ('07', '11', '15'):
        assert sorted(rf[key]) == sorted(wired[key])
