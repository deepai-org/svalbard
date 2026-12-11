import numpy as np, json,hashlib
from pathlib import Path
a=np.loadtxt('driven-lo.dat.gz')
assert np.isfinite(a).all() and (np.diff(a[:,0])>0).all() and a[-1,0]>=15.99e-9
f=2.44e9
metrics=json.load(open('metrics.json'))
result={}
for cycles in (6,8,10):
 t=a[:,0];b=a[t>=t[-1]-cycles/f]
 ph=2*np.pi*f*(b[:,0]-b[-1,0])
 basis=np.column_stack([np.ones_like(ph)]+[fun(n*ph) for n in range(1,10) for fun in (np.cos,np.sin)])
 weights=np.sqrt(np.gradient(b[:,0]))
 fit=np.linalg.lstsq(basis*weights[:,None],b[:,1:]*weights[:,None],rcond=None)[0]
 z=fit[1]-1j*fit[2]
 row={}
 for key,i in [('buffer',0),('mixer',2)]:
  ratio=z[i+1]/z[i]
  row[key]=dict(q_minus_i_deg=float(np.angle(ratio,deg=True)),q_over_i_dB=float(20*np.log10(abs(ratio))))
 row['output_Vpk']=abs(z[4])
 result[cycles]=row
print(json.dumps(result,indent=2))
for key in ('buffer','mixer'):
 assert abs(result[8][key]['q_minus_i_deg']-metrics[key]['q_minus_i_deg'])<0.1
assert abs(result[8]['output_Vpk']/metrics['output_Vpk']-1)<.01
