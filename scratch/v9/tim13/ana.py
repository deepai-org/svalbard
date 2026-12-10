import sys,numpy as np
d=np.loadtxt(sys.argv[1]); t=d[:,0]; V=[d[:,k+1] for k in range(8)]; th=1.475
def cr(v):
    i=np.where((v[:-1]<th)&(v[1:]>=th))[0]; c=t[i]+(th-v[i])*(t[i+1]-t[i])/(v[i+1]-v[i]); return c[c>10e-9]
C=[cr(v) for v in V]; T=np.median(np.diff(C[0])); t0=C[0][0]
ph=sorted(np.median(((c[:20]-t0)%T)) for c in C)
sp=np.diff(ph+[ph[0]+T]); print('f MHz %.1f'%(1e-6/T)); print('spacings ps',' '.join('%.1f'%(s*1e12) for s in sp)); print('worst dev ps %.1f'%(max(abs(sp-T/8))*1e12))
