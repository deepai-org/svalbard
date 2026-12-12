"""Verify the DAC, slicer and actual W7-GEAR receiver model connections."""
from pathlib import Path
import tempfile
import replay
from connected import bench as base
from loaded_n5 import bench as trimmed

def verify(n5=False):
    bench=trimmed if n5 else base
    gen,spef=replay.bind()
    ext=gen/'wrx_cap.ext.spice'
    ref=replay.here.parents[4]/'scratch/timing/handoff/wrx_cap.ext.spice'
    assert bench.sha(ext)=='f58567fe9795975dfe98282aa7c1ba6b9a147754811b469975d0a4a697251eb4'
    def pins(path):
        matches=[row.split()[2:] for row in path.read_text().replace('\n+',' ').splitlines()
                 if row.startswith('.subckt pt_wrx_cap ')]
        row,=matches
        return row
    assert 'WSTB' in pins(ext) and 'WCLK40' not in pins(ext)
    assert 'WCLK40' in pins(ref) and 'WSTB' not in pins(ref)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'top_max.spef'
        path.write_bytes(spef)
        route=bench.network(path)
    replay.controls(route,spef.decode(),loaded=True)
    for code in ((127,128,0,255) if n5 else (0,64)):
        deck,meta=bench.deck(gen,route,code,.45)
        cap,=[line for line in deck.splitlines() if line.startswith('XCAP ')]
        conn=dict(zip(pins(ext),cap.split()[1:-1],strict=True))
        assert [conn[k] for k in ('RCS','B2','B1','PSEL2','PSEL1','PSEL0')]==['vdd','0','vdd','0','0','vdd']
        assert list(bench.sims.SAMPLERS)==['d0','e0','d1','e1','d2','e2','d3','e3']
        for j in range(8):
            node=conn[f'CKP{j}']
            source,=[r for r in deck.splitlines() if r.startswith('V'+node+' ')]
            assert source.split()[:3]==['V'+node,node,'0']
            pulse=list(map(float,source.split('PULSE(')[1].rstrip(')').split()))
            assert pulse[:2]==[0,3.3] and abs(pulse[2]*1e9-1-j*.25)<1e-8
            assert pulse[3:]==[50e-12,50e-12,950e-12,2e-9]
            assert conn['S'+str(j)]=='s'+str(j)
            assert conn['CKP'+str(j)]==('ckp'+str(j) if j else 'ck0')
        assert meta['select']=={'e0':1,'e1':1,'e2':2,'e3':2}
        assert meta['codes']=={'A':code,'B':255-code}
        if n5:
            assert meta['trims']=={f'e{k}':dict(n0=1,n1=0,n2=1) for k in range(4)}
        print(code,replay.sha(deck.encode()))
        yield code,deck,meta

if __name__=='__main__':
    list(verify())
    list(verify(True))
