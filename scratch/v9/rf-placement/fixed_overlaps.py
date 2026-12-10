"""Check for cross-net overlap among proposed fixed Manhattan wires and via pads."""
import argparse
import itertools
import json
from collections import defaultdict
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('paths', type=Path, nargs='+')
args = parser.parse_args()
shapes = defaultdict(list)
for path in args.paths:
    branch = json.loads(path.read_text())
    for i, (start, end) in enumerate(zip(branch['path'], branch['path'][1:])):
        a, x, y = start
        b, u, v = end
        for layer in {a, b}:
            if a != b:
                half = .45  # HMC 2x2 landing
            elif i in branch.get('taper_steps', []):
                if layer != 'Metal5':
                    raise ValueError('unexpected taper layer')
                half = .22
            else:
                half = branch['width_um'][int(layer[-1])-3] / 2
            shapes[branch['net']].append((layer, min(x, u)-half, min(y, v)-half,
                                          max(x, u)+half, max(y, v)+half))

hits = []
for a, b in itertools.combinations(shapes, 2):
    for layer, x, y, u, v in shapes[a]:
        for other, p, q, r, s in shapes[b]:
            if layer != other:
                continue
            rect = [max(x, p), max(y, q), min(u, r), min(v, s)]
            if rect[0] <= rect[2] and rect[1] <= rect[3]:
                hits.append([a, b, layer, rect])
print(json.dumps(dict(nets=sorted(shapes), overlaps=hits), indent=2))
raise SystemExit(bool(hits))
