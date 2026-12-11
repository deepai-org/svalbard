"""Verify the ngspice commands and vector order appended to audited boot decks."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def check(report, decks, runner):
    def sha(data):
        return hashlib.sha256(data).hexdigest()

    if sha(runner.read_bytes()) != report['inputs'][str(runner)]:
        raise ValueError('runner digest mismatch')
    por, spi = re.findall(r' V="([^"]+)"', runner.read_text())
    for name, entry in report['waveforms'].items():
        data = (decks / (name + '.run.spice')).read_bytes()
        vectors = por if name.startswith('powerup_') else spi
        commands = (f'.save {vectors}\n.control\nset num_threads=1\nset wr_singlescale\n'
                    f'set wr_vecnames\noption numdgt=7\nrun\nwrdata /d/{name}.txt {vectors}\n'
                    'quit\n.endc\n.end\n')
        if data.count(b'.save ') != 1 or not data.endswith(commands.encode()):
            raise ValueError(name + ' control block')
        if sha(data) != entry['deck']:
            raise ValueError(name + ' deck digest')
    return len(report['waveforms'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audit', type=Path)
    parser.add_argument('decks', type=Path)
    args = parser.parse_args()
    runner = (Path(__file__).resolve().parents[3] /
              'projects/programmable_transceiver_platform/verification/bootpath/run_deck.sh')
    print(check(json.loads(args.audit.read_text()), args.decks, runner))
