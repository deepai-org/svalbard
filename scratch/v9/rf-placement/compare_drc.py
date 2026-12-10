"""Compare DRC marker geometry and rule for two reports with the same top-cell coordinates."""
import argparse
from collections import Counter
import json
from pathlib import Path
from xml.etree import ElementTree as ET

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('control',type=Path);p.add_argument('candidate',type=Path)
args=p.parse_args()
def items(path):
    root=ET.parse(path)
    return Counter((i.findtext('category'),i.findtext('cell'),tuple(sorted(v.text or '' for v in i.findall('values/value'))))
                   for i in root.findall('./items/item'))
def describe(delta):
    return [dict(category=k,cell=c,geometry=g,count=count) for (k,c,g),count in sorted(delta.items())]
a,b=items(args.control),items(args.candidate)
print(json.dumps(dict(control=a.total(),candidate=b.total(),added=describe(b-a),removed=describe(a-b)),indent=2))
