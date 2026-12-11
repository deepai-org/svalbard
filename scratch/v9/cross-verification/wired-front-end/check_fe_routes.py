"""Validate both HSRX chains, reject cross-polarity opens and duplicate pair capacitance."""
from collections import defaultdict
from pathlib import Path
import hashlib
import json
import math
import sys
from route_fe import pair


def check(lines, totals):
    graph = defaultdict(dict)
    capacitance = defaultdict(float)
    mutual = {}
    for line in lines:
        name, a, b, raw = line.split()
        if name.startswith('R'):
            value = float(raw)
            if a == b or value <= 0 or b in graph[a]:
                raise ValueError(line)
            graph[a][b] = graph[b][a] = value
        else:
            cap = float(raw.removesuffix('p'))
            if cap <= 0 or a == b:
                raise ValueError(line)
            for node in (a,b):
                if node != '0':
                    capacitance[node] += cap
            if '0' not in (a,b):
                key = tuple(sorted((a,b)))
                if key in mutual:
                    raise ValueError('duplicate coupling')
                mutual[key] = cap
    seen = set()
    for side in 'PN':
        prev, node = None, 'hs'+side.lower()
        resistance = cap = 0.
        while node not in seen:
            seen.add(node)
            cap += capacitance[node]
            nxt = set(graph[node]) - {prev}
            if not nxt:
                break
            if len(nxt) != 1:
                raise ValueError('branch')
            prev, node = node, nxt.pop()
            resistance += graph[prev][node]
        if node != 'rx'+side.lower() or not math.isclose(resistance, totals[side]['resistance_sum_ohm']):
            raise ValueError('series path '+side)
        if not math.isclose(cap, totals[side]['capacitance_pF'], abs_tol=1e-9):
            raise ValueError('capacitance '+side)
    if seen != set(graph) or not set(capacitance) <= seen or not mutual:
        raise ValueError('disconnected nodes or missing mutual capacitance')
    return dict(nodes=len(seen), mutual_pF=sum(mutual.values()), mutual_elements=len(mutual))


def audit(path):
    lines, totals = pair(path)
    normal = check(lines, totals)
    coupled = next(x for x in lines if x.startswith('C') and '0' not in x.split()[1:3])
    for fault in [lines[1:], [x.replace('rxp ', 'rxn ') for x in lines], lines+[coupled]]:
        try:
            check(fault, totals)
        except ValueError:
            continue
        raise RuntimeError('missed negative control')
    return dict(spef_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                circuit_sha256=hashlib.sha256(('\n'.join(lines)+'\n').encode()).hexdigest(),
                totals=totals, **normal)


if __name__ == '__main__':
    print(json.dumps({p.name:audit(p) for p in map(Path, sys.argv[1:])}, indent=2))
