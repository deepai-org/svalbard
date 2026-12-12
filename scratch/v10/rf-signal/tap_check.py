"""Replay six AC controls of the RX filter input."""
from pathlib import Path
import json,math,sys,tempfile
import tap
here=Path(__file__).resolve().parent

def verify(src=None):
    for ch in 'iq':
        for mode in ['tap','clamp','both']:
            label=f'ac-{ch}-{mode}'
            dst=here/'evidence'/label
            work=src/label if src else dst
            with tempfile.TemporaryDirectory() as tmp:
                test=Path(tmp)/label
                tap.build(test,ch,mode)
                for p in test.iterdir():
                    if src or p.name in ('tb.cir','inputs.json'):
                        assert (work/p.name).read_bytes()==p.read_bytes(),p
            if src:
                assert (work/'sim.exit').read_text().strip()=='0'
                assert 'No. of Data Rows : 5' in (work/'tb.cir.log').read_text()
            raw=(work/'tran.txt').read_text()
            rows=[list(map(float,row.split())) for row in raw.splitlines()]
            assert [r[0] for r in rows]==[1e6,3e6,5e6,7e6,9e6]
            for freq,core,out in rows:
                if mode=='tap':
                    assert .98<core<1.01 and .95<out<1.05
                else:
                    assert core==0 and 0<out<2e-4
            print(label, '5 MHz gain',rows[2][2], 'dB',round(20*math.log10(rows[2][2]),3))
            if src:
                dst.mkdir(parents=True,exist_ok=True)
                for name in ('tb.cir','inputs.json'):(dst/name).write_bytes((work/name).read_bytes())
                (dst/'tran.txt').write_text(''.join(row.rstrip()+'\n' for row in raw.splitlines()))

if __name__=='__main__':
    verify(Path(sys.argv[1]) if len(sys.argv)>1 else None)
