# Known-answer check of the kl_abstract PIN_UP trace on the por GDS (INT-38): with Via4-on-FuseTop excluded, the traced vss
# Metal4 must keep the vss edge strap and must not reach the vcap strap. Run: SIGNOFF_CHIP=rf kl.sh lvs/por_pinup_trace.py
# Expect: "old vss ... covers vcap strap True" (the bug reproduced) and "fix vss ... covers vss strap True covers vcap strap False".
import klayout.db as db, gzip
ly=db.Layout(); ly.read('/repo/projects/programmable_transceiver_platform/analog/core_support/por/gds/gf180mcu_ocd_ip__por.gds.gz'); c=ly.cell('gf180mcu_ocd_ip__por')
MET=[('Metal1',(34,0),None),('Metal2',(36,0),(35,0)),('Metal3',(42,0),(38,0)),('Metal4',(46,0),(40,0)),('Metal5',(81,0),(41,0))]
vcap_strap=db.Region(db.DBox(54.4,0.4,181.0,1.7).to_itype(ly.dbu)); vss_strap=db.Region(db.DBox(54.4,-2.2,181.0,-0.8).to_itype(ly.dbu))
for fix in (False,True):
    l2n=db.LayoutToNetlist(db.RecursiveShapeIterator(ly,c,[])); lay={}
    for ln,d,v in MET:
        lay[ln]=l2n.make_layer(ly.find_layer(*d),ln)
        if v: lay['V'+ln]=l2n.make_layer(ly.find_layer(*v),'V'+ln)
    if fix:
        ft=l2n.make_layer(ly.find_layer(75,0),'ft'); lay['VMetal5']=lay['VMetal5']-ft; l2n.register(lay['VMetal5'],'v5n')
    prev=None
    for ln,d,v in MET:
        l2n.connect(lay[ln])
        if v: l2n.connect(lay['V'+ln]); l2n.connect(lay[prev],lay['V'+ln]); l2n.connect(lay['V'+ln],lay[ln])
        prev=ln
    l2n.extract_netlist()
    for s in c.shapes(ly.find_layer(34,10)).each():
        if s.is_text() and s.text.string in ('vss','vdd3v3'):
            net=l2n.probe_net(lay['Metal1'],db.Point(s.text.trans.disp))
            m4=l2n.shapes_of_net(net,lay['Metal4'],True)
            print('fix' if fix else 'old', s.text.string, 'M4 area um2',round(m4.area()*1e-6,1),'covers vss strap',not (m4&vss_strap).is_empty(),'covers vcap strap',not (m4&vcap_strap).is_empty())
