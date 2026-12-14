import pya
l=pya.Layout(); l.read('/e/pll_ring_kx2.gds'); t=l.top_cell()
v=pya.Layout(); v.read('/e/vfloor.gds'); vt=v.top_cell(); dbu=0.001; U=lambda x:int(round(x/dbu))
def P(k):
    r=pya.Region(); it=t.begin_shapes_rec(l.layer(*k))
    while not it.at_end():
        path=[l.cell(e.inst().cell_index).name for e in it.path()]
        if not any('dcf_taps' in p for p in path):
            pg=it.shape().polygon
            if pg is not None: r.insert(pg.transformed(it.trans()))
        it.next()
    r.merge(); return r
def V(k):
    r=pya.Region(vt.begin_shapes_rec(v.layer(*k))); r.merge(); return r
# vfloor shapes excluding stubs we delete (ENB/VCTRL M5 stubs + their via4) and excluding the VDD/VSS M5 straps (same-net with pll straps)
rmM5=pya.Region(); 
for b in [(2.78,11.4,3.22,31.72),(9.98,29.76,10.42,31.72),(4.0,0.0,6.0,32.5),(7.0,0.0,9.0,32.5)]: rmM5.insert(pya.DBox(*b).to_itype(dbu))
rmV4=pya.Region()
for b in [(2.87,11.49,3.13,11.75),(10.07,29.85,10.33,30.11)]: rmV4.insert(pya.DBox(*b).to_itype(dbu))
metal={(34,0):0.3,(35,0):0.3,(36,0):0.3,(38,0):0.3,(42,0):0.3,(40,0):0.3,(46,0):0.3,(41,0):0.3,(81,0):0.3}
devk=[(21,0),(22,0),(30,0),(31,0),(32,0),(33,0),(204,0)]
PL={k:P(k) for k in list(metal)+devk}
VL={k:V(k) for k in list(metal)+devk}
VL[(81,0)]=VL[(81,0)]-rmM5; VL[(41,0)]=VL[(41,0)]-rmV4
vd=pya.Region(); pd=pya.Region()
for k in devk: vd+=VL[k]; pd+=PL[k]
ok=[]
for ox in (40.0,80.0,120.0,0.0):
  for oy100 in range(17000,63000,20):
    oy=oy100/100; tr=pya.ICplxTrans(1,0,False,U(ox),U(oy))
    if not (vd.transformed(tr).sized(U(1.5))&pd).is_empty(): continue
    bad=False
    for k,s in metal.items():
        if not (VL[k].transformed(tr).sized(U(s))&PL[k]).is_empty(): bad=True; break
    if not bad: ok.append((ox,oy))
print('clean placements',len(ok)); 
import itertools
for ox,g in itertools.groupby(ok,key=lambda q:q[0]):
    ys=[q[1] for q in g]
    # compress into ranges
    rs=[]; s=ys[0]; p=ys[0]
    for y in ys[1:]:
        if y-p>0.021: rs.append((s,p)); s=y
        p=y
    rs.append((s,p)); print(ox,rs[:30])
