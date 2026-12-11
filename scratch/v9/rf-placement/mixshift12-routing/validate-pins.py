"""Check every retained port and all circuit joins against the RF physical reference."""
import argparse
import collections
import json
import re
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
for name in ('reference','expected_ports','measurements','output'):
    p.add_argument(name,type=Path)
a=p.parse_args()
ports=json.loads(a.expected_ports.read_text())
rows=json.loads(a.measurements.read_text())
ref=json.loads(a.reference.read_text())
assert set(rows)==set(ports) and all(set(rows[n]['pins'])==set(v) for n,v in ports.items())
def clusters(table):
    groups=collections.defaultdict(list)
    for n,r in table.items():
        if r['connected']:groups[tuple(r['common'][0])].append(n)
    return [frozenset(v) for v in groups.values()]
refs=[v for v in clusters(ref) if len(v)>1]
wanted=[]
for names in refs:
    hook=re.fullmatch(r'(VDD|VSS)__HK\d+',next(iter(names)))
    if hook:
        pattern=hook[1]+r'__HK\d+'
        assert all(re.fullmatch(pattern,n) for n in names)
        group=frozenset(n for n in rows if re.fullmatch(pattern,n))
    else:group=names.intersection(rows)
    if group:wanted.append(group)
covered=set().union(*wanted)
wanted.extend(frozenset([n]) for n in rows if n not in covered)
actual=set(clusters(rows))
missing=[n for n,v in rows.items() if not v['connected']]
split_ports={n:sorted(pin for pin,hits in r['pins'].items() if len(hits)!=1)
             for n,r in rows.items() if any(len(hits)!=1 for hits in r['pins'].values())}
report=dict(split_ports=split_ports,nets=len(rows),ports=sum(map(len,ports.values())),disconnected=missing,
            missing_groups=sorted(sorted(v) for v in set(wanted)-actual),
            extra_groups=sorted(sorted(v) for v in actual-set(wanted)))
a.output.write_text(json.dumps(report,indent=2))
raise SystemExit(bool(missing or split_ports or set(wanted)!=actual))
