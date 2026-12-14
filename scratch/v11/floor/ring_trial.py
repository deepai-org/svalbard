"""RF board replay of candidate CDR rings. Falsification only, not final-layout evidence."""
from pathlib import Path
import hashlib,json,sys
from gaps import here,v10
sys.path.insert(0,str(v10))
import sparse
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build(d,corner,variant,stop=640):
    assert variant in ('base','kx2','flA','flB1','flB2','xr10','xr5')
    assert corner in ('tt','ss','ff') and stop in (320,640,960)
    sparse.build(d,corner,'sparse')
    source=v10/'evidence'/('board-sparse-'+corner)
    for f in ('inputs.json','tb.cir'):assert sha(d/f)==sha(source/f)
    deck=d/'tb.cir'
    ring=d/'pt_pll_ring.rc.spice'
    meta=d/'inputs.json'
    m=json.loads(meta.read_text())
    t=m['enable_ns']
    text=deck.read_text()
    if variant!='base':
        ref=here.parent/'rf/evidence/keeper-ff/inputs.json'
        signed=json.loads(ref.read_text())['hashes']
        if corner=='ff':assert m['hashes'][ring.name]==sha(ring)
        # Generate the independently checked FF keeper model, identical transistor
        # geometry at all three corners. No change to the extracted RC values.
        from tempfile import TemporaryDirectory
        sys.path.insert(0,str(here.parent/'rf'))
        import keeper
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/'kx2'
            keeper.build(src)
            assert sha(src/ring.name)==signed[ring.name]
            assert sha(ring)=='788b33e8dcfd7a4c09e4c87dbd7c0b4caf5d2afb97e7be0c628c8e3605a9c80e'
            ring.write_bytes((src/ring.name).read_bytes())
    if variant.startswith('xr'):
        body=ring.read_text()
        old='X133 ATB_VCTRL.t0 a_4186_42096.t0 VSS.t114 ppolyf_u_1k r_width=1u r_length=20u'
        assert body.count(old)==1
        ring.write_text(body.replace(old,old.replace('20u',variant[2:]+'u')))
    if variant=='flA':
        assert 'XPll w54 w68 0 0 w59 w202 w21 w33 ph2 ph3 ph4 ph5 ph6 ph7 w233 w205 refo w63 ' in text
        text=text.replace('XPll ','''VFLM rx fld 0
RFL1 fld vfl 45k
RFL2 vfl 0 60k
XFLN fld vfl w63 0 nfet_03v3 w=2u l=1u
XPll ''')
    if variant.startswith('flB'):
        assert text.count('XPll w54 w68 0 0 w59 w202 w21 w33 ph2 ph3 ph4 ph5 ph6 ph7 w233 w205 refo w63 ')==1
        top=200 if variant=='flB1' else 150
        text=text.replace('XPll ',f'''VFLM rx fld 0
RFB fld vfg {top}k
XFD1 vfg vfg vfm 0 nfet_03v3 w=2u l=1u
XFD2 vfm vfm 0 0 nfet_03v3 w=2u l=1u
XFLN fld vfg w63 0 nfet_03v3 w=4u l=1u
XPll ''')
    probes={'registered_hold':'v(xpll.xhf.q.t3)','bias_cap':'v(xpll.a_4186_42096.t0)','reset':'v(xpll.xhf.enb.t10)'}
    probes.update({f'o{i}':f'v(xpll.xring.o{i}.t0)' for i in range(8)})
    if variant=='flA':probes.update(floor_gate='v(vfl)',floor_supply_A='i(vflm)')
    if variant.startswith('flB'):probes.update(floor_gate='v(vfg)',floor_mid='v(vfm)',floor_supply_A='i(vflm)')
    extra=' '+' '.join(probes.values())
    m['columns'].extend(probes)
    text='\n'.join(line+extra if line.startswith(('.save ','wrdata ')) else line for line in text.splitlines())+'\n'
    assert text.count(extra)==2 and text.count(f'tran 500n {t+320}n 0 2u')==1
    assert text.count('12p 12p 12p 48p')==1
    text=text.replace(f'tran 500n {t+320}n 0 2u',f'tran 500n {t+stop}n 0 2u').replace('12p 12p 12p 48p','8p 8p 8p 32p')
    deck.write_text(text)
    m.update(variant=variant,stop_ns=stop,diagnostic=True)
    for f in (deck,ring,Path(__file__)):m['hashes'][f.name]=sha(f)
    meta.write_text(json.dumps(m,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),*sys.argv[2:4],int(sys.argv[4]))
