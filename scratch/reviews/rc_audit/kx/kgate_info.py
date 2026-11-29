import sys
exec(open('kgate.py').read().split("ids = {k: i")[0])
co_po = S['CO'] & S['PO']
po_route = (S['PO'] - gates)
print('poly outside gates um2', round(po_route.area()*ly.dbu**2,1), 'pieces', po_route.count())
print('contacts on poly', co_po.count(), 'gates', gates.count())
for k in ('M1','M2','M3','M4','M5','V1','V2','V3','V4'): print(k, S[k].count(), round(S[k].area()*ly.dbu**2,1))
# poly islands: each connected poly piece (merged), how many gates per island and contacts per island
isl = S['PO'].merged()
import collections
st = collections.Counter()
for p in isl.each():
    r = db.Region(p); g = (r & comp).count(); c = (co_po & r).count(); st[(g, c)] += 1
print('poly islands (gates, contacts): count', sorted(st.items())[:12])
b = S['PO'].bbox(); print('net bbox um', b.left*ly.dbu, b.bottom*ly.dbu, b.right*ly.dbu, b.top*ly.dbu)
print('source region bbox', [ (p.bbox().left*ly.dbu, p.bbox().bottom*ly.dbu, p.bbox().width()*ly.dbu, p.bbox().height()*ly.dbu) for p in src.each()])
