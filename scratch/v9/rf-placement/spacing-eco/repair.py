"""Replay the RF spacing ECO on the original ground-link DEF and project onto its fixed routes."""
from pathlib import Path
import re,hashlib,sys,json
base=Path(sys.argv[1])
out=Path(sys.argv[2])
p=base/'route/routed.def'
assert hashlib.sha256(p.read_bytes()).hexdigest() == '72f54d6c813be916962fce2852b678d55a0ffdb0f1c9c69b31986486aff0be69'
lines=['']+p.read_text().splitlines()
def cut(a,b):
 for i in range(a,b+1):lines[i]=''
def sub(i,a,b):
 assert str(a) in lines[i],(i,a)
 lines[i]=lines[i].replace(str(a),str(b))
def move(a,b,x,y):
 for i in range(a,b+1):lines[i]=lines[i].replace(str(x),str(y))
cut(49061,49081)
for i in (49082,49083):move(i,i,3907540,3907300)
sub(49082,1122460,1121900)
cut(61049,61081)
lines[61082]='      + FIXED Metal5 ( 3205900 4063300 ) ( 3236020 * )'
move(61083,61083,4063620,4063300)
cut(61096,61115)
move(61116,61117,3584890,3585300)
sub(61116,2994950,2994900)
cut(56186,56187)
sub(56188,731580,731080)
# Bring the first HOST_CLK branch onto the main trunk.
move(49054,49057,3217390,3217300)
move(49099,49101,2265900,2266100)
move(56161,56163,940580,941080)
cut(56163,56163)
# Refine hook end extensions at crowded corners.
for l in Path(__file__).with_name('owners.txt').read_text().splitlines():
 r,x,y,*pieces=l.split()
 x,y=int(x),int(y)
 for token in pieces:
  n,i=token.rsplit(':',1);i=int(i)
  if '__HK' not in n:continue
  s=lines[i]
  pts=re.findall(r'\( (\d+|\*) (\d+|\*) (\d+) \)',s)
  if len(pts)!=2:continue
  for a,b,e in pts:
   u,v=int(a if a!='*' else pts[0][0]),int(b if b!='*' else pts[0][1])
   if max(abs(x-u),abs(y-v))<550:
    s=s.replace(f'( {a} {b} {e} )',f'( {a} {b} 100 )')
  lines[i]=s
# VREF widths
rule='\n'.join(lines[24:34]).split(';')[0].replace('SIGW','VREF_DRC').replace('1120','640')+' ;'
sub(23,'12','13')
lines[23]+='\n'+rule
sub(56143,'SIGW','VREF_DRC')
move(51928,51930,2458010,2456970)
move(51946,51955,3355040,3355100)
move(52084,52086,3096010,3095950)
move(52566,52570,2487960,2488060)
move(52609,52616,3012960,3012910)
move(52642,52643,3408960,3408830)
move(61082,61083,4063300,4063500)
lines[61082]='      + FIXED Metal5 ( 3205900 4063300 ) ( * 4063500 )\n      NEW Metal5 ( 3205900 4063500 ) ( 3236020 * )'
move(61176,61179,3186300,3186360)
move(54684,54694,600320,600420)
move(57679,57691,3258080,3258240)
move(57938,57942,3249120,3249280)
move(58430,58446,450800,450620)
move(60853,60867,2956800,2956880)

updated='\n'.join(l for l in lines if l)+'\n'
assert hashlib.sha256(updated.encode()).hexdigest()=='7de6a92082175b10971d2442a080213d111af5d4bc71cf50f646d97c8b9d77ec'
before=p.read_text()
source=(base/'design.def').read_text()
def nets(s):
 return {m[1]:m[0] for m in re.finditer(r'(?m)^[ \t]*- (\S+) [^;]+;',s.split('\nNETS ')[1].split('\nEND NETS')[0])}
def norm(s):
 def absolute(m):
  x,y,a,b,c,d=m.groups()
  return f'( {x} {y}{a} ) ( {x if b=="*" else b} {y if c=="*" else c}{d} )'
 return re.sub(r'\( (\d+) (\d+)([^)]*?) \) \( (\d+|\*) (\d+|\*)([^)]*?) \)',absolute,s.strip())
fixed=json.loads((base/'fixed_names.json').read_text())
a,b=nets(before),nets(source)
assert all([norm(s) for s in a[n].split('+ FIXED',1)[1].split(';')[0].strip().splitlines()]==[norm(s) for s in b[n].split('+ FIXED',1)[1].split(';')[0].strip().splitlines()] for n in fixed)

c=nets(updated)
assert set(a)==set(c)
changed=sorted(n for n in a if a[n].split()!=c[n].split())
print("nonfixed",set(changed)-set(fixed))
assert set(changed)<=set(fixed)
print('changed',len(changed),changed)
for n in changed:
 old=b[n]
 header=old.split('+ FIXED')[0]
 if n=='VREF_CONV':header=header.replace('SIGW','VREF_DRC')
 body=c[n].split('+ FIXED')[1]
 assert source.count(old)==1
 source=source.replace(old,header+'+ FIXED'+body)
rule=updated.split('NONDEFAULTRULES 13 ;')[1].split('    - SIGW\n')[0]
source=source.replace('NONDEFAULTRULES 10 ;\n','NONDEFAULTRULES 11 ;'+rule)
out.mkdir(exist_ok=False)
(out/'edited-fixed.def').write_text(source)
(out/'routed.def').write_text(updated)
(out/'changes.json').write_text(json.dumps(changed,indent=2)+'\n')
