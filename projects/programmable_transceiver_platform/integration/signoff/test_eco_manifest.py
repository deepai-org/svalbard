"""Synthetic references exercise selection only. Never write into the source tree."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import eco_route


class ManifestTest(unittest.TestCase):
    def test_selection(self):
        for chip, original in eco_route.REFERENCES.copy().items():
            with self.subTest(chip=chip), TemporaryDirectory() as tmp:
                root = Path(tmp)
                ref = root / original.name
                ref.write_bytes(original.read_bytes())
                candidate = root / (ref.stem + '-v11.sha256')
                run = root / 'eco.sha256'
                changed = set(eco_route.STREAMS)
                if chip == 'rf':
                    changed.update(['obs/unfilled.json', 'obs/filled.json'])

                def modify(names):
                    return b''.join(b'0' * 64 + row[64:] if row[66:].decode().strip() in names else row
                                    for row in ref.read_bytes().splitlines(keepends=True))

                with patch.dict(eco_route.REFERENCES, {chip: ref}):
                    run.write_bytes(ref.read_bytes())
                    self.assertEqual(eco_route.reviewed_manifest(run, chip), ref)
                    valid = modify(changed)
                    run.write_bytes(valid)
                    self.assertRaises(ValueError, eco_route.reviewed_manifest, run, chip)
                    candidate.write_bytes(valid)
                    self.assertEqual(eco_route.reviewed_manifest(run, chip), candidate)
                    for invalid in [modify(changed | {'route/routed.def'}), modify({'chip/pt_chip_top.gds'}),
                                    valid[:-2], valid + b'\n', valid.replace(b'0'*64, b'z'*64),
                                    valid.replace(b'chip/pt_chip_top.gds', b'chip/other.gds')]:
                        run.write_bytes(invalid)
                        self.assertRaises(ValueError, eco_route.reviewed_manifest, run, chip)
                        candidate.write_bytes(invalid)
                        self.assertRaises(ValueError, eco_route.reviewed_manifest, run, chip)
                        candidate.write_bytes(valid)

if __name__ == '__main__':
    unittest.main()
