"""Generate a short 1 Vpp/leg control without changing any network."""
from pathlib import Path
import re,sys
def build(original):
    pattern=r'^(VS(?:ip|in|qp|qn) \S+ 0 sin\(0 -?)2\.0( 2400000000\.0 [^\n]+)$'
    s,count=re.subn(pattern,r'\g<1>0.5\2',original,flags=re.M)
    assert count==4 and s.count('tran 20p 180n 0 8p')==1
    return s.replace('tran 20p 180n 0 8p','tran 20p 20n 0 8p')
if __name__=='__main__':
    src,dst=map(Path,sys.argv[1:])
    dst.write_text(build(src.read_text()))
