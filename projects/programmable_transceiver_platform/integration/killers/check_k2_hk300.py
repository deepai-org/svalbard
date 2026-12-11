"""Independent geometry and mutation tests for the M4 VSS__HK300 abutment."""
import hashlib,json,sys
import klayout.db as db
from k2_joint import shared_dbu,status
reports=[]
for path in sys.argv[1:]:
    with open(path,'rb') as f:digest=hashlib.sha256(f.read()).hexdigest()
    layout=db.Layout()
    layout.read(path)
    assert layout.dbu==.001
    top=layout.cell('pt_chip_top')
    box=db.Box(3438500,2406000,3441500,2409000)
    def piece(name):
        inst,=[i for i in top.each_inst() if i.cell.name==name]
        assert inst.trans==db.Trans()
        it=inst.cell.begin_shapes_rec_touching(layout.layer(46,0),box)
        return (db.Region(it)&db.Region(box)).merged()
    grid,wire=piece('pt_pdn'),piece('pt_top_wiring')
    assert grid.count()==wire.count()==1 and (grid&wire).is_empty()
    edge,=list((grid.edges()&wire.edges()).each())
    assert edge.bbox()==db.Box(3440080,2407360,3440080,2407640)
    records={}
    for case,moved in [('actual',wire),('gap',wire.moved(-1,0)),('corner',wire.moved(0,1640))]:
        shared=shared_dbu({'M4':moved},{'M4':grid})
        state=status(0,0,shared,0,0,0)
        assert state==('edge' if case=='actual' else 'NO JOINT')
        assert shared==(280 if case=='actual' else 0)
        if case=='corner':assert not moved.interacting(grid).is_empty()
        if case=='gap':assert moved.interacting(grid).is_empty()
        if case=='actual':assert (moved+grid).merged().count()==1
        records[case]=dict(shared_nm=shared,status=state)
    reports.append(dict(sha256=digest,edge_nm=str(edge),tests=records))
print(json.dumps(reports,indent=2))
