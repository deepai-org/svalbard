from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from check_wells_fill import LAYERS, digest, fill, manifest, wells


class TestReports(unittest.TestCase):
    def test_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            data = p/'input'
            data.write_text('original')
            m = p/'input.sha256'
            m.write_text(f'{digest(data)}  input\n')
            manifest(m, [data])
            with self.assertRaises(ValueError):
                manifest(m, [p/'other'])
            data.write_text('replacement')
            with self.assertRaises(ValueError):
                manifest(m, [data])

    def test_fill(self):
        gds = Path('filled.gds')
        zero = dict.fromkeys(LAYERS, 0)
        real = dict(gds=str(gds), dummies=dict.fromkeys(LAYERS, 20), seeded={}, fail=0,
                    in_pad=0, in_boxes=0, in_boxes_block=0, touch=zero, in_pad_per_layer=zero.copy())
        seeded = deepcopy(real)
        seeded.update(seeded=dict(Metal1=1, pad=1, boxes=1), fail=3, in_pad=1, in_boxes=1)
        seeded['touch']['Metal1'] = 1
        seeded['in_pad_per_layer']['Metal3'] = 1
        for i in range(1, 4):
            seeded['dummies'][f'Metal{i}'] += 1
        self.assertEqual(fill(real, seeded, gds)['dummies'], 140)
        for key, value in [('gds', 'other.gds'), ('touch', zero), ('dummies', real['dummies']),
                           ('seeded', {}), ('in_boxes', 0)]:
            with self.assertRaises(ValueError):
                fill(real, dict(seeded, **{key: value}), gds)

    def test_wells(self):
        run = Path.cwd()
        reports = {}
        for mode, findings in [('none', []),
                               ('spice_wrong_bulk', [dict(kind='wrong_domain_5v_pmos_bulk',
                                subckt='K8_SEED', master='pad_refpad', bulk='DVDD')]),
                               ('gds_drop_ntap', [dict(kind='untapped_active_nwell', cell='a', count=1)])]:
            reports[mode] = dict(chip='rf', run_dir=str(run), pass_=not findings, p0_findings=findings,
                seed_defect=dict(mode=mode, applied=bool(findings), seeded_cell='a'),
                counts=dict(spice_blocks_scanned=53, wellmerge_findings=0, gds_cells_scanned=72,
                    gds_nwell_total=5, gds_nwell_active_total=4, gds_lvpwell_total=2,
                    gds_pad_cells_checked=3, spice_mos_scanned=43836 + int(mode=='spice_wrong_bulk')))
        wells('rf', run, reports)
        for mode in reports:
            partial = reports.copy()
            del partial[mode]
            with self.assertRaises(ValueError):
                wells('rf', run, partial)
        reports['spice_wrong_bulk']['counts']['spice_mos_scanned'] -= 1
        with self.assertRaises(ValueError):
            wells('rf', run, reports)
