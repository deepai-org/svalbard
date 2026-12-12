"""Check the RF TX rail crossing on the filled stream and its final DEF."""
from pathlib import Path
import hashlib,json,sys
from check_main import here,hashes
target=here/'routes/rail-crossing.json'
release=dict((p,h) for h,p in map(str.split,(here/'release/inputs.sha256').read_text().splitlines()))
def verify(data):
    assert data['gds']==release['rf/analog_filled.gds']
    assert data['def']==hashes['route/routed.def']
    assert data['rail']==[[919000,4012120,919000,4045480,1000],[919000,4045480,950480,4045480,1000]]
    required={'Metal3':{'LO_IN','LO_IP'},'Metal4':{'TXLO_IP'},'Metal5':{'BBI_TX_N'}}
    for layer,names in required.items():
        found=set()
        for net,x1,y1,x2,y2 in data['overlaps'][layer]:
            assert 918500<=x1<x2<=919500 and 4012120<=y1<y2<=4045480
            found.add(net)
        assert names<=found
    assert data['missing_nm2']==0
def measure(gds,routed):
    import klayout.db as db
    sys.path.insert(0,str(here.parents[4]/'projects/programmable_transceiver_platform/integration/assembly'))
    from route_rc_gate import parse_def
    def sha(p):
        with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    layout=db.Layout()
    layout.read(gds)
    assert abs(layout.dbu-.001)<1e-12
    wiring=layout.cell('pt_top_wiring')
    assert any(i.cell_index==wiring.cell_index() and i.cplx_trans==db.ICplxTrans() for i in layout.cell('pt_chip_top').each_inst())
    def area(layer,box):
        li=layout.find_layer(layer,0)
        metal=db.Region(db.RecursiveShapeIterator(layout,wiring,li,box,True))
        return (db.Region(box)-metal).area()
    names={'LO_IN','LO_IP','TXLO_IP','BBI_TX_N'}
    _,nets=parse_def(routed,names|{'RAIL_rf_tx'})
    rail=sorted([[*a,*b,round(w*1000)] for l,a,b,w in nets['RAIL_rf_tx']['segs'] if l=='Metal2'])
    missing=0
    for x,y,u,v,w in rail:
        half=w//2
        box=db.Box(x-half,y,u+half,v) if x==u else db.Box(x,y-half,u,v+half)
        missing+=area(36,box)
    x,y,u,v,w=rail[0]
    vertical=db.Box(x-w//2,y,u+w//2,v)
    layers={'Metal3':42,'Metal4':46,'Metal5':81}
    hits={k:[] for k in layers}
    for name in sorted(names):
        for l,(a,b),(c,d),width in nets[name]['segs']:
            if l not in layers or b!=d or a==c:continue
            half=round(500*width)
            cross=vertical & db.Box(min(a,c),b-half,max(a,c),b+half)
            if cross.area()<=0:continue
            missing+=area(layers[l],cross)
            hits[l].append([name,cross.left,cross.bottom,cross.right,cross.top])
    return {'gds':sha(gds),'def':sha(routed),'rail':rail,'overlaps':hits,'missing_nm2':missing}
if __name__=='__main__':
    if len(sys.argv)==3:
        data=measure(*sys.argv[1:])
        verify(data)
        print(json.dumps(data,indent=2))
    else:
        assert len(sys.argv)==1
        data=json.loads(target.read_text())
        verify(data)
        for layer in data['overlaps']:
            bad={**data,'overlaps':{**data['overlaps'],layer:[]}}
            try:verify(bad)
            except AssertionError:continue
            raise AssertionError(layer)
        print('64.84 um Metal2, direct vertical lift blocked on all three upper layers')
