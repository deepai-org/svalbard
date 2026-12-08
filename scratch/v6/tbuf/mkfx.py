"""Build a tbdc fixture: v5 fx_rc.spice (lifecycle fixture with the v5 R+C buffer) with the buffer subckt replaced by
<rcx dir>/buffer_compensated_flat.rc.spice (ports reordered by name to the fixture order).  usage: mkfx.py <rcxdir> <out>"""
import sys
src=open('/home/ubuntu/svalbard-v5a-wtx/scratch/v5/wtx08/tbuf/fx_rc.spice').read().split('\n')
s=next(i for i,l in enumerate(src) if l.startswith('.subckt buffer_compensated_flat '))
e=next(i for i in range(s,len(src)) if src[i].startswith('.ends'))
rc=open(sys.argv[1]+'/buffer_compensated_flat.rc.spice').read().split('\n')
a=next(i for i,l in enumerate(rc) if l.startswith('.subckt buffer_compensated_flat '))
b=next(i for i in range(a,len(rc)) if rc[i].startswith('.ends'))
assert set(rc[a].split()[2:])==set(src[s].split()[2:])
open(sys.argv[2],'w').write('\n'.join(src[:s]+[src[s]]+rc[a+1:b]+['.ends buffer_compensated_flat']+src[e+1:]))
