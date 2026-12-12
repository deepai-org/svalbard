"""Cut just the single Metal3 signal rectangle intersecting the chosen point."""
from pathlib import Path
import hashlib
import sys
src=Path(sys.argv[1])
assert hashlib.sha256(src.read_bytes()).hexdigest()=='c6daf91ec07ce5895a8a53c7afe200c0d5dd4fec3d9903db4b1db6fa2688ee50'
s=src.read_text()
s=s.replace('for _, g in M:',"for _, g in [('M3',42)]:",1)
s=s.replace('for s in rm: s.delete(); n += 1',"""for s in rm:
                    print(c.name,s.bbox(),s.is_path(),flush=True)
                    assert c.name=="pt_top_wiring" and s.bbox().contains(box.center()) and s.bbox().height()<=500 and s.bbox().width()>80000
                    print('cut',c.name,s.bbox(),flush=True)
                    s.delete()
                    n+=1""")
s=s.replace("l2n =", "assert n==1\nl2n =",1)
assert 'assert n==1' in s
sys.argv=[str(src),*sys.argv[2:],'NEGCUT=2320.995,3121.435,2321.005,3121.445']
exec(compile(s,str(src),'exec'))
