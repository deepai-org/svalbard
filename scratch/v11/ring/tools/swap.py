import pya
l=pya.Layout(); l.read('/s/swap/pub.gds'); tgt=l.cell('pt_pll_ring__ct_ring9')
n=pya.Layout(); n.read('/s/swap/new9.gds'); src=n.cell('ct_ring9')
assert n.dbu==l.dbu and src.child_cells()==0
tgt.clear_shapes(); assert tgt.child_cells()==0
for li in n.layer_indexes():
    info=n.get_info(li); dl=l.layer(info)
    tgt.shapes(dl).insert(src.shapes(li))
l.write('/s/swap/pll_ring_kx2.gds')
# verify
v=pya.Layout(); v.read('/s/swap/pll_ring_kx2.gds'); print('top',v.top_cell().name,v.top_cell().dbbox(),v.cells())
