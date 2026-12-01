import sys,re,json
def parse(mag, W, H):
    sec=None; rects={}; labels=[]
    xs=[];ys=[]
    for l in open(mag):
        m=re.match(r'<< (\S+) >>',l)
        if m: sec=m.group(1); continue
        t=l.split()
        if t and t[0]=='rect':
            x1,y1,x2,y2=map(int,t[1:5]); rects.setdefault(sec,[]).append((x1,y1,x2,y2)); xs+=[x1,x2]; ys+=[y1,y2]
        if t and t[0]=='flabel': labels.append((t[1],*map(int,t[2:6]),t[-1]))
        if t and t[0]=='port': labels[-1]=labels[-1]+('PORT',)
    return rects,labels
mag,W,H=sys.argv[1],float(sys.argv[2]),float(sys.argv[3])
rects,labels=parse(mag,W,H)
allr=[r for v in rects.values() for r in v]
X=max(r[2] for r in allr); Y=max(r[3] for r in allr); x0=min(r[0] for r in allr); y0=min(r[1] for r in allr)
s=0.005
print('extent um',(X-x0)*s,(Y-y0)*s, 'origin', x0*s,y0*s)
out={}
for lb in labels:
    if lb[-1]!='PORT': continue
    lay,a,b,c,d,name=lb[:6]
    cx,cy=(a+c)/2,(b+d)/2
    hit=[r for r in rects.get(lay,[]) if r[0]<=cx<=r[2] and r[1]<=cy<=r[3]]
    r=max(hit,key=lambda r:(r[3]-r[1])*(r[2]-r[0])) if hit else (a,b,c,d)
    out[name]=dict(layer=lay,x0=round(r[0]*s,3),y0=round(r[1]*s,3),x1=round(r[2]*s,3),y1=round(r[3]*s,3))
print(json.dumps(out))
