import numpy as np,sys
for d in sys.argv[1:]:
    a=np.loadtxt(d+'/tran.txt');t=a[:,0];y=a[:,9];v=a[:,6]
    e=t[1:][(y[:-1]<1.475)&(y[1:]>=1.475)];e=e[e>15e-9];p=np.diff(e)
    st=[(round(e[i]*1e9,1),round(p[i]*1e9,1)) for i in range(1,len(p)-1) if p[i]>2.0*max(p[i-1],p[i+1])]
    l=e[e>t[-1]-50e-9]
    print(d,'end',round(t[-1]*1e9,1),'rises',len(e),'maxper',round(p.max()*1e9,1),'at',round(e[p.argmax()]*1e9,1),'abrupt',st,'f50',round((len(l)-1)/(l[-1]-l[0])/1e6) if len(l)>2 else None,'vctrl min',round(v[t>25e-9].min(),3),'end',round(v[-1],3))
