"""Freeze selected complete regular-net paths in a routed DEF without changing terminal names or NDRs."""
import argparse
import re
from pathlib import Path

def freeze(source, names):
    if not names or len(set(names)) != len(names):
        raise ValueError('Supply distinct target nets')
    sections = re.split(r'(?m)^(NETS \d+ ;\s*$|END NETS\s*$)', source)
    if len(sections)!=5:
        raise ValueError('Expected one regular NETS section')
    changed=set()
    pattern=r'(?ms)^([ \t]*-\s+(\S+)\s+)(.*?;[ \t]*$)'
    def convert(m):
        name=m[2]
        if name not in names: return m[0]
        if name in changed: raise ValueError(f'Duplicate net {name}')
        changed.add(name)
        body,n=re.subn(r'\+\s+ROUTED(?=\s+Metal\d)', '+ FIXED', m[3])
        if not n: raise ValueError(f'No regular routed path on {name}')
        return m[1]+body
    sections[2]=re.sub(pattern,convert,sections[2])
    if set(names)!=changed: raise ValueError(f'Missing nets: {set(names)-changed}')
    return ''.join(sections)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('net',nargs='+')
    a=p.parse_args()
    if a.source.resolve()==a.output.resolve(): p.error('use a distinct output')
    a.output.write_text(freeze(a.source.read_text(),a.net))
