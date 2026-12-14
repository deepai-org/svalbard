# v11 ECO r2: insert pt_vfloor into pt_pll_ring (kx2) at (40, 382.2) - a placement where no vfloor shape on M1-M4/vias/
# device layers is within 0.3 um (metal) / 1.5 um (device) of an existing shape; VDD/VSS join through the coinciding
# 2 um Metal5 straps (x 44-46 VDD, 47-49 VSS). VCTRL and ENB are routed on Metal4 to their Metal5 tracks (x 60, x 107.4).
import pya
dbu=0.001; ox,oy=40.0,382.2
U=lambda x:int(round(x/dbu)); B=lambda x0,y0,x1,y1: pya.Box(U(x0),U(y0),U(x1),U(y1))
l=pya.Layout(); l.read('/e/pll_ring_kx2.gds'); t=l.top_cell(); assert t.name=='pt_pll_ring'
v=pya.Layout(); v.read('/e/vfloor.gds')
def occ(k,box):
    r=pya.Region(); it=t.begin_shapes_rec_touching(l.layer(*k),box)
    while not it.at_end():
        pg=it.shape().polygon
        if pg is not None: r.insert(pg.transformed(it.trans()))
        it.next()
    return r&pya.Region(box)
def clear(k,box,sp=0.3): return occ(k,box.enlarged(U(sp),U(sp))).is_empty()
# routes chosen BEFORE inserting vfloor; vfloor's own shapes are checked separately below
VCT_Y=(oy+29.78,oy+30.18)
vct_m4=B(50.0,VCT_Y[0],60.31,VCT_Y[1]); vct_v4=B(59.87,VCT_Y[0]+0.07,60.13,VCT_Y[1]-0.07)
assert clear((46,0),vct_m4) and clear((41,0),vct_v4,0.3) and clear((40,0),vct_m4,0.0), 'VCTRL corridor'
assert not occ((81,0),vct_v4).is_empty(), 'ATB_VCTRL M5 over via'
# ENB: pad at local (2.8..3.45, 11.42..11.82); find a clean M4 track y in [oy+11.42, oy+20] from x 42.8 to 107.71
enb=None
for k in range(0,400):
    y0=oy+11.42+k*0.02; y1=y0+0.4
    tr=B(42.8,y0,107.71,y1)
    if clear((46,0),tr) and clear((40,0),tr,0.0) and clear((41,0),tr,0.0):
        enb=(y0,y1); break
assert enb, 'no ENB track'
enb_jog=B(42.8,oy+11.42,43.45,enb[1]); enb_m4=B(42.8,enb[0],107.71,enb[1]); enb_v4=B(107.27,enb[0]+0.07,107.53,enb[1]-0.07)
assert not occ((81,0),enb_v4).is_empty(), 'ENB M5 over via'
print('ENB track y',enb,'VCTRL track y',VCT_Y)
# vfloor copy, uniquified; drop ENB/VCTRL M5 stubs+via4 and every label-layer shape (texts + pin boxes)
vf=l.create_cell('pt_pll_ring__pt_vfloor'); vf.copy_tree(v.cell('pt_vfloor'))
for inst in vf.each_inst():
    cc=l.cell(inst.cell_index)
    if not cc.name.startswith('pt_pll_ring__'): cc.name='pt_pll_ring__vfloor__'+cc.name.split('$')[0].replace('pt_vfloor__','')
rm={(81,0):[B(2.78,11.4,3.22,31.72),B(9.98,29.76,10.42,31.72)],(41,0):[B(2.87,11.49,3.13,11.75),B(10.07,29.85,10.33,30.11)]}
n=0
for (a,b),bx in rm.items():
    li=l.layer(a,b)
    for s in list(vf.shapes(li).each()):
        if s.bbox() in bx: vf.shapes(li).erase(s); n+=1
for li in l.layer_indexes():
    if l.get_info(li).datatype==10:
        for s in list(vf.shapes(li).each()): vf.shapes(li).erase(s); n+=1
print('vfloor shapes removed',n)
# the ENB/VCTRL routes must not touch vfloor's own other nets: check against vfloor M4 (excluding the ENB pad / VCTRL piece)
vm4=pya.Region(vf.begin_shapes_rec(l.layer(46,0))).transformed(pya.Trans(U(ox),U(oy)))
own=pya.Region(B(42.8,oy+11.42,43.45,oy+11.82))+pya.Region(B(42.25,oy+29.78,50.4,oy+30.18))
others=vm4-own
for nm,bx in (('enb_jog',enb_jog),('enb_m4',enb_m4),('vct_m4',vct_m4)):
    hit=(pya.Region(bx).sized(U(0.3))&others)
    assert hit.is_empty(), (nm,[str(p.bbox()) for p in hit.each()])
t.insert(pya.CellInstArray(vf.cell_index(),pya.Trans(U(ox),U(oy))))
m4,v4=l.layer(46,0),l.layer(41,0)
for li,bx in ((m4,vct_m4),(v4,vct_v4),(m4,enb_jog),(m4,enb_m4),(v4,enb_v4)): t.shapes(li).insert(bx)
# dcf taps near the vfloor devices
dev=pya.Region()
for k in [(21,0),(22,0),(30,0),(31,0),(32,0),(204,0)]: dev+=pya.Region(vf.begin_shapes_rec(l.layer(*k))).transformed(pya.Trans(U(ox),U(oy)))
keep=dev.sized(U(1.6)); taps=l.cell('pt_pll_ring__pt_pll_ring_dcf_taps')
tt=[i for i in t.each_inst() if i.cell_index==taps.cell_index()][0].trans; nt=0
for k in [(22,0),(31,0),(32,0)]:
    li=l.layer(*k)
    for s in list(taps.shapes(li).each()):
        if not (pya.Region(s.polygon.transformed(tt))&keep).is_empty(): taps.shapes(li).erase(s); nt+=1
print('dcf tap shapes removed',nt)
l.write('/e/pll_ring_kx2_vf.gds')
c=pya.Layout(); c.read('/e/pll_ring_kx2_vf.gds'); print('top',c.top_cell().name,c.top_cell().dbbox(),'cells',c.cells())
