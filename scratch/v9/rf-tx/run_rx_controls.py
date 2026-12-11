from pathlib import Path
import concurrent.futures, hashlib, re, subprocess, gzip, shutil, time, os, json
import numpy as np
root=Path.cwd()
d=root/'rx-controls'
d.mkdir(exist_ok=True)
levels=(-30,-24,-36)
ref=Path('/tmp/v9b-release-integration/scratch/v8/rf-chain')
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def compress(p):
 with p.open('rb') as src, gzip.open(d/(p.name+'.gz'),'wb') as dst:shutil.copyfileobj(src,dst)
def check(p):
 a=np.loadtxt(p,skiprows=1)
 assert a.ndim==2 and a.shape[1]==3 and np.isfinite(a).all() and (np.diff(a[:,0])>0).all() and abs(a[0,0]-50e-9)<1e-11 and abs(a[-1,0]-550e-9)<1e-11
def deck(level):return (root/'rx'/f'rx{level}.sp').read_text()
def sources():
 paths=[root/'rx'/f'rx{x}.sp' for x in levels]+[root/'rx-loads.json',root/'top_max.spef',ref/'rx_mixed.py']
 for dep in re.findall(r'^\.(?:include|lib) (\S+)',deck(-30),re.M):paths.append(root/'rx'/dep)
 return {str(p):digest(p) for p in paths}
inputs=sources()
(d/'sources.json').write_text(json.dumps(inputs,indent=2))
shutil.copyfile(root/'rx/lna_extpr.spice',d/'lna_extpr.spice')
def simulate(task):
 name,level,expr=task
 src=deck(level)
 pair='sin(2*pi*2.404e9*time)+sin(2*pi*2.406e9*time)'
 assert src.count(pair)==src.count(f'rx{level}.dat')==1
 text=src.replace(pair,expr).replace(f'rx{level}.dat',name+'.dat')
 path=d/(name+'.sp')
 path.write_text(text)
 while int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0])<42*1024*1024:time.sleep(30)
 with (d/(name+'.log')).open('w') as log:
  subprocess.run(['nice','-n','19','ngspice','-b',path.name],cwd=d,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,check=True,timeout=5400)
 p=d/(name+'.dat')
 check(p)
 compress(p)
 print(name,digest(path),digest(p),flush=True)
tasks=[('zero',-30,'0')]+[(f'{name}{level}',level,f'sin(2*pi*2.40{freq}e9*time)') for level in levels for name,freq in [('tone4',4),('wanted',6)]]
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
 for f in [pool.submit(simulate,t) for t in tasks]:f.result()
assert sources()==inputs
for level in levels:
 p=root/'rx'/f'rx{level}.dat'
 check(p)
 compress(p)
with (d/'mixed.json').open('w') as out:
 subprocess.run(['python3',ref/'rx_mixed.py',d,'--levels','-36','-30','-24'],stdout=out,check=True)
