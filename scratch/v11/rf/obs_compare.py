"""Check crossing sensitivity for the 640 MHz controls, independent of PLL startup."""
import gzip,json
import numpy as np
from observe_check import here,verify,edges
if not __debug__:raise RuntimeError('assertions required')
def check():
    for src in (8,14):
        for n in (0,2):
            d=here/'evidence'/f'burst{src}-n{n}'
            verify(d,False)
            m=json.loads((d/'inputs.json').read_text())
            assert m['src']==src and m['divider_log2']==n and m['drive']=='ideal640'
            a=np.loadtxt(gzip.open(d/'tran.txt.gz'))
            t=a[:,0]*1e9
            t,a=t[t>=5],a[t>=5]
            assert len(edges(t,a[:,2]))==80 and len(edges(t,a[:,3]))==20
            expect=20>>n
            assert len(edges(t,a[:,-2]))==expect
            counts=[]
            for v in (.99,1.65,2.31):
                r=edges(t,a[:,-1],v)
                counts.append(len(r))
                if n==2:
                    assert len(r)==5 and np.max(abs(np.diff(r)-25))<.1
                else:assert len(r)<expect
            print(src,n,counts)
if __name__=='__main__':check()
