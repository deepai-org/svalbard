"""RF floor D/E at the extracted reset and VCTRL nodes, no new layout RC."""
from ring_trial import build as base, Path, json, sys, sha
def build(d,corner,variant,stop=640):
    if variant not in ('flD','flE'):return base(d,corner,variant,stop)
    base(d,corner,'kx2',stop)
    meta=d/'inputs.json'
    m=json.loads(meta.read_text())
    ring=d/'pt_pll_ring.rc.spice'
    circuit=ring.read_text()
    assert circuit.count('.ends')==1 and 'X225 ATB_VCTRL.t3 XHF.ENB.t10' in circuit
    assert 'vfg' not in circuit.lower() and 'vfm' not in circuit.lower()
    bias=('RFB VDD vfg 300k\nXFLE vfg XHF.ENB.t10 VSS VSS nfet_03v3 w=1u l=0.28u'
          if variant=='flD' else 'XFPB vfg XHF.ENB.t10 VDD VDD pfet_03v3 w=1u l=14u')
    body=f'''{bias}
XFD1 vfg vfg vfm VSS nfet_03v3 w=2u l=2u
XFD2 vfm vfm VSS VSS nfet_03v3 w=2u l=2u
XFLN VDD vfg ATB_VCTRL.t3 VSS nfet_03v3 w=8u l=1u
.ends'''
    ring.write_text(circuit.replace('.ends',body))
    deck=d/'tb.cir'
    extra=' v(xpll.vfg) v(xpll.vfm)'
    text='\n'.join(line+extra if line.startswith(('.save ','wrdata ')) else line for line in deck.read_text().splitlines())+'\n'
    assert text.count(extra)==2 and text.count('8p 8p 8p 32p')==1
    deck.write_text(text.replace('8p 8p 8p 32p','6p 6p 6p 24p'))
    m['columns'].extend(['floor_gate','floor_mid'])
    m['variant']=variant
    for f in (deck,ring,Path(__file__)):m['hashes'][f.name]=sha(f)
    meta.write_text(json.dumps(m,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),*sys.argv[2:4],int(sys.argv[4]))
