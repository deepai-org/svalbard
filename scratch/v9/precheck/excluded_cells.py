"""Compare reachable GDS cells with the old and new library exclusion files."""
import argparse
import fnmatch
import hashlib
import json
import re
from pathlib import Path

import klayout.db as db

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('old', type=Path)
parser.add_argument('new', type=Path)
parser.add_argument('gds', type=Path, nargs='+')
args = parser.parse_args()
lib = 'gf180mcu_as_sc_mcu7t3v3'
def rules(root):
    files = root / 'gf180mcuD/libs.tech/librelane' / lib
    if not files.is_dir():
        raise FileNotFoundError(files)
    return {p.name: sorted({r for line in p.read_text().splitlines()
                            if (r := line.partition('#')[0].strip())})
            for p in files.glob('*_exclude.cells')}

old, new = rules(args.old), rules(args.new)
if not new or not old:
    raise ValueError('missing library exclusion manifests')
results = []
for p in args.gds:
    ly = db.Layout()
    ly.read(str(p))
    top = ly.cell('pt_chip_top')
    names = {ly.cell(i).name for i in top.called_cells()}
    used = sorted(n for n in names if lib+'__' in n)
    if not used:
        raise ValueError('expected reachable library cells')
    aliases = {n: re.sub(r"\$[0-9]+$", "", n[n.index(lib+"__"):]) for n in used}
    matches = {}
    for k, patterns in new.items():
        matched = lambda pats: {n for n in used for pat in pats if fnmatch.fnmatchcase(aliases[n], pat)}
        cur, prev = matched(patterns), matched(old.get(k, []))
        matches[k] = dict(used_excluded=sorted(cur), newly_excluded_used=sorted(cur-prev),
                          added_patterns=sorted(set(patterns)-set(old.get(k, []))))
    parents = {}
    newly = {cell for entry in matches.values() for cell in entry['newly_excluded_used']}
    for idx in set(top.called_cells()) | {top.cell_index()}:
        parent = ly.cell(idx)
        for inst in parent.each_inst():
            child = inst.cell.name
            if child in newly:
                counts = parents.setdefault(child,{})
                counts[parent.name] = counts.get(parent.name,0) + max(1,inst.na)*max(1,inst.nb)
    with p.open('rb') as f:
        sha = hashlib.file_digest(f,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else hashlib.sha256(f.read()).hexdigest()
    results.append(dict(gds=str(p),sha256=sha,reachable_library_cells=aliases,exclusions=matches,direct_parent_instances=parents))
print(json.dumps(results,indent=2))
