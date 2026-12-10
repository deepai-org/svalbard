"""Read differential-leg endpoint resistances independently from a native OpenRCX SPEF."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve


def measurements(path):
    raw = path.read_bytes()
    source = raw.decode()
    if not re.search(r'^\*R_UNIT 1 OHM$', source, re.M):
        raise ValueError('Expected ohms')
    names = dict(re.findall(r'^(\*\d+) (\S+)$', source.split('*D_NET', 1)[0], re.M))
    results = {}
    for ident, body in re.findall(r'^\*D_NET (\*\d+) [^\n]+\n(.*?)^\*END$', source, re.M | re.S):
        name = names[ident]
        if not re.fullmatch(r'(TX_MAIN|TX_POST|HSRX)_[PN]', name):
            continue
        if name.startswith('HSRX'):
            owners = {'ctle','pad_hs_rx'}
            pin = name.replace('HSRX', 'RX')
        else:
            owners = {'wiredtx','pad_wire_tx'}
            pin = name.removeprefix('TX_')
        terms = []
        for node in re.findall(r'^\*I (\S+) ', body.split('*CAP')[0], re.M):
            inst, port = node.split(':',1)
            if port == pin and names[inst] in owners:
                terms.append((names[inst],node))
        if {i for i,_ in terms} != owners or len(terms) != 2:
            raise ValueError(f'Wrong endpoints on {name}: {terms}')
        edges = []
        for line in body.split('*RES\n')[1].splitlines():
            if line.strip():
                _, a, b, r = line.split()
                if float(r) <= 0:
                    raise ValueError(f'Nonpositive resistor on {name}')
                edges.append((a,b,1/float(r)))
        ground, drive = [n for _,n in sorted(terms)]
        nodes = sorted({n for a,b,_ in edges for n in (a,b)} - {ground})
        idx = {n:i for i,n in enumerate(nodes)}
        rows, cols, vals = [], [], []
        for a,b,g in edges:
            for n,o in [(a,b),(b,a)]:
                if n != ground:
                    rows.append(idx[n])
                    cols.append(idx[n])
                    vals.append(g)
                    if o != ground:
                        rows.append(idx[n])
                        cols.append(idx[o])
                        vals.append(-g)
        G = coo_matrix((vals,(rows,cols)),shape=(len(nodes),len(nodes))).tocsc()
        current = np.zeros(len(nodes))
        current[idx[drive]] = 1
        v = spsolve(G,current)
        if not np.isfinite(v).all() or np.max(np.abs(G@v-current))>1e-7:
            raise ValueError(f'Disconnected or inaccurate solve for {name}')
        results[name] = round(float(v[idx[drive]]),4)
    if len(results) != 6:
        raise ValueError(f'Only {len(results)} target nets extracted')
    return dict(spef_sha256=hashlib.sha256(raw).hexdigest(),ohms=results)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('spef',nargs='+',type=Path)
    args=p.parse_args()
    print(json.dumps({str(path):measurements(path) for path in args.spef},indent=2))
