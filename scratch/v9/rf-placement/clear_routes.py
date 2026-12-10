"""Clear routing geometry from named regular nets while retaining every terminal and NDR."""
import argparse
import re
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('source',type=Path)
p.add_argument('destination',type=Path)
p.add_argument('names',nargs='+')
a=p.parse_args()
if a.source.resolve()==a.destination.resolve():p.error('output must be distinct')
sections=re.split(r'(?m)^(NETS \d+ ;\s*$|END NETS\s*$)',a.source.read_text())
if len(sections)!=5:raise ValueError('regular NETS section missing')
for net in a.names:
    pattern=r'(?ms)^([ \t]*- '+re.escape(net)+r'\s+[^;]*?)\s+\+ (?:ROUTED|FIXED|COVER)\b[^;]+;'
    sections[2],n=re.subn(pattern,r'\1 ;',sections[2])
    if n!=1:raise ValueError(f'missing or duplicate route on {net}')
a.destination.write_text(''.join(sections))
