import pya
def get(f,n):
    l=pya.Layout(); l.read('/s/swap/%s.gds'%f); c=l.cell(n); r={}
    for li in l.layer_indexes():
        g=pya.Region(c.begin_shapes_rec(li)); g.merge()
        if not g.is_empty(): r[(l.get_info(li).layer,l.get_info(li).datatype)]=g
    return r
p=get('pll_ring_kx2','pt_pll_ring__ct_ring9')
for f in ('old9','new9'):
    q=get(f,'ct_ring9'); out=[]
    for k in sorted(set(p)|set(q)):
        x=(p.get(k,pya.Region())^q.get(k,pya.Region())); 
        if not x.is_empty(): out.append((k,round(x.area()*1e-6,2),x.count()))
    print(f,out)
