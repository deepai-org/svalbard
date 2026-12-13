import pya, sys
l=pya.Layout(); l.read('/c/pt_chip_top.gds')
names=[c.name for c in l.each_cell() if 'ring9' in c.name]; print('ring9 cells',names)
tgt=l.cell('pt_pll_ring__ct_ring9'); assert tgt is not None and tgt.child_cells()==0
def reg(lay,c):
    r={}
    for li in lay.layer_indexes():
        g=pya.Region(c.begin_shapes_rec(li)); g.merge()
        if not g.is_empty(): r[(lay.get_info(li).layer,lay.get_info(li).datatype)]=g
    return r
p=pya.Layout(); p.read('/c/pub_pll_ring.gds'); rp=reg(p,p.cell('pt_pll_ring__ct_ring9')); rt=reg(l,tgt)
d=[k for k in set(rp)|set(rt) if not (rp.get(k,pya.Region())^rt.get(k,pya.Region())).is_empty()]
print('chip cell vs published macro cell diff layers',d); assert not d
n=pya.Layout(); n.read('/c/new9.gds'); src=n.cell('ct_ring9')
tgt.clear_shapes()
for li in n.layer_indexes(): tgt.shapes(l.layer(n.get_info(li))).insert(src.shapes(li))
o=pya.SaveLayoutOptions(); l.write('/c/pt_chip_top.new.gds',o)
v=pya.Layout(); v.read('/c/pt_chip_top.new.gds'); rn=reg(v,v.cell('pt_pll_ring__ct_ring9')); rs=reg(n,src)
print('post-swap vs new cell diff',[k for k in set(rn)|set(rs) if not (rn.get(k,pya.Region())^rs.get(k,pya.Region())).is_empty()]); print('top',v.top_cell().name,v.top_cell().dbbox(),v.cells(),'orig cells',l.cells())
