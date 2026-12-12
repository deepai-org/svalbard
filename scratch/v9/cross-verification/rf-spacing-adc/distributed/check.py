"""Regenerate the exact contact decks and check their electrical topology."""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

if not __debug__:
    raise RuntimeError('Assertions required')
here = Path(__file__).resolve().parent

def audit(deck, expected):
    tree = defaultdict(list)
    caps = defaultdict(float)
    pairs = 0
    lines = deck.split('.subckt external_contact_lo rx_ip rx_in rx_qp rx_qn vdd\n')[1]
    for row in lines.splitlines():
        if not row.startswith(('Rw', 'Cc', 'Cg')):
            break
        part, a, b, value = row.split()
        if part.startswith('Rw'):
            tree[a].append((b, float(value)))
            tree[b].append((a, float(value)))
        else:
            assert value.endswith('p')
            assert (b == '0') == part.startswith('Cg')
            pairs += b != '0'
            for node in (a,b):
                if node != '0':
                    caps[node] += float(value[:-1])
    assert pairs == expected['mutual_pairs']
    seen = set()
    for suffix in ('ip','in','qp','qn'):
        net = expected['summary']['LO_'+suffix.upper()]
        start = 'lo'+suffix
        dist = {start:0}
        stack = [(start,None)]
        while stack:
            node,parent = stack.pop()
            for child,r in tree[node]:
                if child == parent:
                    continue
                assert child not in dist and r > 0
                dist[child] = dist[node] + r
                stack.append((child,node))
        assert len(dist) == net['segments']+1 and seen.isdisjoint(dist)
        seen.update(dist)
        assert {n:dist[n] for n in (start,'rx_'+suffix,'tx_'+suffix)} == net['path_ohm']
        assert abs(sum(caps[n] for n in dist)-net['pF']) < 1e-5
    assert seen == tree.keys() and caps.keys() <= seen

for corner in ('min','max'):
    directory = here if corner == 'min' else here.parents[2]/'rf-tx/tx-spacing-eco'
    with tempfile.TemporaryDirectory() as temp:
        spef = Path(temp)/'top.spef'
        spef.write_bytes(gzip.decompress((directory/f'top_{corner}.spef.gz').read_bytes()))
        out = Path(temp)/'model'
        subprocess.run([sys.executable,here/'routed_lo.py',here.parent/'contact/contact.spice',spef,out],check=True)
        summary = json.loads((out/'network.json').read_text())
        assert summary == json.loads((here/f'{corner}.json').read_text())
        deck = (out/'contact.spice').read_bytes()
        assert hashlib.sha256(deck).hexdigest() == (here/f'{corner}.sha256').read_text().strip()
        audit(deck.decode(),summary)
        changed = ''.join(row for row in deck.decode().splitlines(True) if not row.startswith('Rw0 '))
        try:
            audit(changed,summary)
        except AssertionError:
            pass
        else:
            raise AssertionError('Missing wire went undetected')
        print(corner,summary['mutual_pairs'],'coupling terms, four LO trees, missing-wire control rejected')
