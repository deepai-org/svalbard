"""Measure port-to-device terminal resistance in a single full-mesh RC subcircuit."""
import json
from pathlib import Path
import sys

import numpy as np

def terminal_resistances(rows, port):
    resistors = []
    terminals = set()
    for fields in rows:
        if fields[0].startswith('R') and fields[1].split('.')[0] == port:
            _, a, b, resistance = fields[:4]
            assert b.split('.')[0] == port
            resistors.append((a, b, float(resistance)))
        if fields[0].startswith('X'):
            terminals.update(n for n in fields[1:] if n == port or n.startswith(port + '.'))
    nodes = sorted({n for a, b, _ in resistors for n in (a, b)} - {port})
    index = {n: i for i, n in enumerate(nodes)}
    g = np.zeros((len(nodes), len(nodes)))
    for a, b, resistance in resistors:
        conductance = 1 / resistance
        for n in (a, b):
            if n != port:
                g[index[n], index[n]] += conductance
        if port not in (a, b):
            g[index[a], index[b]] -= conductance
            g[index[b], index[a]] -= conductance
    diag = np.diag(np.linalg.inv(g))
    return {n: round(float(diag[index[n]]), 3) if n != port else 0.0 for n in sorted(terminals)}

if __name__ == '__main__':
    rc = Path(sys.argv[1])
    rows = [line.split() for line in rc.read_text().splitlines() if line.strip()]
    print(json.dumps({p: terminal_resistances(rows, p) for p in sys.argv[2:]}, indent=2))
