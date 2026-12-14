"""FF wired maximum-SPEF enable under a DC start or a cold supply ramp."""
import sys,gzip,json,hashlib,tempfile,io
from pathlib import Path
import numpy as np
from wired_clock import crossings
if not __debug__:raise RuntimeError('assertions required')
here=Path(__file__).resolve().parent
v10=here.parents[1]/'v10/wired-enable'
signals=('vdd vreg en enr_src enr enr_bias ribias holdp xpll.hold.t0 xpll.hold.t1 vctrl refp ph0 ckp0 fbck lock').split()
signals.extend(f'xpll.xring.o{i}.t0' for i in range(8))
def digest(data):return hashlib.sha256(data).hexdigest()
def build(dest,case):
    assert case in ('cold','settled','vf-cold','vf-settled')
    src=(v10/'max/tb.cir').read_bytes()
    assert digest(src)==json.loads((v10/'max/verified.json').read_text())['deck']
    dest.mkdir()
    cold=case.endswith('cold')
    vf=case.startswith('vf-')
    offset=12000 if cold else 0
    deck=[]
    for line in src.decode().splitlines():
        k=line.split()[0] if line.strip() else ''
        if k=='.include' and '/foss/' not in line:
            name=line.split()[1]
            (dest/name).write_bytes(gzip.decompress((v10/(name+'.gz')).read_bytes()))
        if k=='.lib':line=line.replace('typical','ff')
        if k in ('.ic','let','set','wrdata','tran','.save','.control','.endc','.end'):continue
        if k in ('VDD','VREG','VCM','VPRE') and cold:
            head,value=line.rsplit(' ',1)
            line=f'{head} PWL(0 0 12u {value})'
        if k=='VPC':
            ramp='0 0 12000n 3.3' if cold else '0 3.3'
            line=f'VPC pc 0 PWL({ramp} {offset+25}n 3.3 {offset+26}n 0)'
        if k=='VREF':line=line.replace('3.3 5n',f'3.3 {offset+5}n')
        if k in ('VEN','VENR'):line=line.replace('2n 0 2.1n',f'{offset+10}n 0 {offset+10}.1n')
        if k=='IRB':line=f'IRB vreg ribias PWL(0 0 {offset+10}n 0 {offset+10}.1n 10u)'
        if k=='VVEN':line='VVEN ven 0 0'
        if k in ('VIP','VIN'):
            # Hold data static, as no payload should be sent until clock acquisition.
            level='1.1' if k=='VIP' else '0.9'
            line=line.split('PWL')[0]+(f'PWL(0 0 12u {level})' if cold else level)
        if k.startswith('B'):line=line.replace('V=3.3','V=v(vdd)')
        deck.append(line)
    columns=signals.copy()
    if vf:
        ring=gzip.decompress((here.parent/'floor/vf.rc.spice.gz').read_bytes())
        assert digest(ring)=='fb6d1fbc82aa83f07d0f3ad6e83ff3a6ad2ab43cad9e58b1ccf1833a44ad268d'
        (dest/'pt_pll_ring.rc.spice').write_bytes(ring)
        deck=[line.replace('VPFD pfd 0 0','VPFD pfd vdd 0').replace('.options klu','.options sparse')
              for line in deck if not line.startswith(('VPRE ','VPC ','SPRE ','.model swpre '))]
        columns[16:16]=['xpll.xhf.q.t3','xpll.xhf.enb.t11','xpll.a_9000_79468#']
    cols=' '.join('v('+s+')' for s in columns)
    deck+=['Vstep step 0 pulse(0 1 %dn 8p 8p 8p 32p)'%(offset+1),'Rstep step 0 1g',
           '.save '+cols,'.control','set numdgt=13','tran 10n %dn 0 20n'%(offset+(600 if vf else 60)),
           'set wr_singlescale','wrdata tran.txt '+cols,'quit','.endc','.end']
    text='\n'.join(deck)+'\n'
    assert 'typical' not in text and '.ic ' not in text and text.count('Reroute')==32
    assert 'PULSE(0 3.3 %dn'%(offset+5) in text and text.count(f'{offset+10}.1n')==3
    (dest/'tb.cir').write_text(text)
    m=dict(case=case,offset=offset,image='sha256:490e0fc74972de2e995f1fd70e4ae3ed7f4a7457e1d922a999e270d7ec0460d7',
        columns=columns,files={p.name:digest(p.read_bytes()) for p in sorted(dest.iterdir())})
    (dest/'inputs.json').write_text(json.dumps(m,indent=2)+'\n')

def analyze(data,m):
    a=np.loadtxt(io.BytesIO(data))
    t=a[:,0]*1e9-m['offset']
    assert t[0]<=-m['offset']+.001 and abs(t[-1]-(600 if m['case'].startswith('vf-') else 60))<1e-5 and np.isfinite(a).all() and np.all(np.diff(t)>0)
    x=dict(zip(m['columns'],a[:,1:].T,strict=True))
    for key,rail in [('vdd',3.3),('vreg',2.95)]:
        expect=rail*np.clip((t+12000)/12000,0,1) if m['offset'] else rail
        assert np.max(abs(x[key]-expect))<1e-4
    summary=dict(sha256=digest(data),rows=len(t),max_step_after_5ns_ps=float(1000*max(np.diff(t[t>=5]))))
    for key in m['columns'][:-8]:
        level=1.475 if key in ('vreg','ph0','fbck','lock') else 1.65
        v=x[key]
        rises=crossings(t,v,level)
        summary[key]=dict(at_5_10_20_30_40_50_60ns=np.interp([5,10,20,30,40,50,60],t,v).tolist(),
            rises_ns=rises[rises>=10].tolist(),late_range_V=[float(min(v[t>=40])),float(max(v[t>=40]))])
    o=a[t>=40,-8:]
    summary['late_min_V']=o.min(axis=0).tolist()
    summary['late_max_V']=o.max(axis=0).tolist()
    return summary

def verify(case,source=None):
    dest=here/('startup-'+case)
    d=source or dest
    with tempfile.TemporaryDirectory() as td:
        fresh=Path(td)/'in'
        build(fresh,case)
        for p in fresh.iterdir():
            if source or p.name in ('tb.cir','inputs.json'):assert p.read_bytes()==(d/p.name).read_bytes()
    if source:
        log=(d/'tb.cir.log').read_text()
        assert (d/'sim.exit').read_text().strip()=='0' and 'ngspice-46 done' in log and 'aborted' not in log and 'Error:' not in log
        data=(d/'tran.txt').read_bytes()
    else:data=gzip.decompress((d/'tran.txt.gz').read_bytes())
    result=analyze(data,json.loads((d/'inputs.json').read_text()))
    if source:
        dest.mkdir()
        for f in ('tb.cir','inputs.json'):(dest/f).write_bytes((d/f).read_bytes())
        (dest/'tran.txt.gz').write_bytes(gzip.compress(data,mtime=0))
        (dest/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    else:assert result==json.loads((dest/'result.json').read_text())
    print(case,result['max_step_after_5ns_ps'],result['enr']['rises_ns'],len(result['ph0']['rises_ns']),len(result['ckp0']['rises_ns']))
if __name__=='__main__':
    if sys.argv[1]=='build':build(Path(sys.argv[3]),sys.argv[2])
    elif sys.argv[1]=='archive':verify(sys.argv[2],Path(sys.argv[3]))
    else:
        for case in sys.argv[1:]:verify(case)
