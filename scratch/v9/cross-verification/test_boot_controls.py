import hashlib
from pathlib import Path
import tempfile
import unittest

from boot_controls import check


class ControlsTest(unittest.TestCase):
    def test_commands_and_vectors_even_with_matching_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = root / 'runner'
            runner.write_text(' V="v(por)"\n V="v(a) v(b)"\n')
            deck = root / 'spi_tt.run.spice'
            valid = ('.save v(a) v(b)\n.control\nset num_threads=1\nset wr_singlescale\n'
                     'set wr_vecnames\noption numdgt=7\nrun\nwrdata /d/spi_tt.txt v(a) v(b)\n'
                     'quit\n.endc\n.end\n')

            def audit(text):
                deck.write_text(text)
                report = dict(inputs={str(runner): hashlib.sha256(runner.read_bytes()).hexdigest()},
                              waveforms={'spi_tt': {'deck': hashlib.sha256(deck.read_bytes()).hexdigest()}})
                return check(report, root, runner)

            self.assertEqual(audit(valid), 1)
            for text in (valid.replace('run\n', 'run\nalter v1=0\n'),
                         valid.replace('v(a) v(b)', 'v(b) v(a)'),
                         valid.replace('spi_tt.txt', 'other.txt')):
                with self.assertRaisesRegex(ValueError, 'control block'):
                    audit(text)
