"""Accelerated RF disable/re-enable stress. Not an end-to-end SPI timing test."""
from final_ring import build as first,Path,sha,sys,json
import numpy as np
def build(d,corner,variant='restart',stop=1240):
    if variant!='restart':return first(d,corner,variant,stop)
    assert stop==1240
    first(d,corner,'vf',640)
    meta=d/'inputs.json'
    m=json.loads(meta.read_text())
    deck=d/'tb.cir'
    s=deck.read_text()
    t=m['enable_ns']
    assert m['events_ns']['off']==t+100500 and m['events_ns']['restart']==t+201000
    # 500 ns active, 100 ns disabled, 640 ns after restart. Retain the
    # 40 MHz reference phase and board gate order. Resample the two
    # inter-command rail plateaus, preserving the local step responses.
    for rail in ('tx','rx'):
        prefix=f'V{rail}rail {rail} 0 PWL('
        old=s.split(prefix)[1].split('+ )')[0]
        rows=old.strip().splitlines()
        a=np.array([r.split()[1:] for r in rows],float)
        times=a[:,0]*1e9-t
        out=[]
        for line,x in zip(rows,times):
            if x<=450:out.append(line)
            elif 100500<=x<=100565 or x>=201000:
                shift=100000 if x<201000 else 200400
                out.append(f'+ {(x+t-shift)*1e-9:.14e} {line.split()[2]}')
        for end in (450,):
            out.insert(sum(times<=end),f'+ {(t+end)*1e-9:.14e} {np.interp(end,times,a[:,1]):.14e}')
        assert all(float(u.split()[1])<float(v.split()[1]) for u,v in zip(out,out[1:]))
        assert all(any(abs(float(q.split()[1])*1e9-t-off)<.0001 for q in out) for off in [0,500,600])
        s=s.replace(prefix+old,prefix+'\n'+'\n'.join(out)+'\n')
    orig=f'VRX ens 0 PWL(0 0 {t}n 0 {t}.1n 3.3)'
    assert s.count(orig)==1 and s.count(f'tran 500n {t+640}n')==1
    s=s.replace(orig,orig[:-1]+f' {t+500}n 3.3 {t+500}.1n 0 {t+600}n 0 {t+600}.1n 3.3)')
    deck.write_text(s.replace(f'tran 500n {t+640}n',f'tran 500n {t+stop}n'))
    m.update(variant=variant,stop_ns=stop,off_after_ns=500,restart_after_ns=600,accelerated=True)
    for p in (deck,Path(__file__)):m['hashes'][p.name]=sha(p)
    meta.write_text(json.dumps(m,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),sys.argv[2])
