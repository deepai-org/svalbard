"""Exercise extracted DAC and slicer together through the four wired threshold nets."""
import hashlib,json,sys,shutil,subprocess,re
from pathlib import Path
from collections import Counter
import sims,wrx_flow

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def network(path):
    s=path.read_text()
    assert '*R_UNIT 1 OHM' in s and '*C_UNIT 1 PF' in s
    names={v:k for k,v in re.findall(r'^(\*\d+) (\S+)$',s,re.M)}
    nodes={}
    lines=[]
    caps=[]
    for name in ('VTAP','VTAN','VTBP','VTBN',*(f'SLS[{j}]' for j in range(8))):
        index=names[name]
        body,=re.findall(r'^\*D_NET '+re.escape(index)+r' (.*?)(?=^\*END)',s,re.S|re.M)
        head,parts=body.split('*CAP')
        c,r=parts.split('*RES')
        local={names['slicer']+':'+name:name.lower(),names['vthdac']+':'+name:'src_'+name.lower()}
        if name=='VTAP':
            local[names['atb1_leaf11']+':NODE']='atb_open'
        if name.startswith('SLS'):
            j=int(name[4])
            pin='DE'[j%2]+str(j//2)
            local={names['slicer']+':'+pin:pin.lower(),names['wrx_cap']+':S'+str(j):f's{j}'}
            diode=re.findall(r'^\*I (\*\d+:A) I \*D pt_antdiode',head,re.M)
            assert len(diode)==2
            for k,d in enumerate(diode):
                local[d]=f'ad_{j}_{k}'
                lines.append(f'Dad{j}_{k} 0 {local[d]} diode_nd2ps_03v3 area=36p pj=24u')
        assert set(re.findall(r'^\*I (\S+) ',head,re.M))==local.keys()
        edges=r.strip().splitlines()
        for row in edges:
            _,a,b,val=row.split()
            assert float(val)>0
            for n in (a,b):
                if n not in local:
                    assert n.startswith(index+':')
                    local[n]='wire_'+name.replace('[','').replace(']','')+'_n'+n.split(':')[1]
            lines.append(f'Rvt{len(lines)} {local[a]} {local[b]} {val}')
        assert len(edges)==len(local)-1
        assert nodes.keys().isdisjoint(local)
        nodes.update(local)
        entries=[row.split()[1:] for row in c.strip().splitlines()]
        assert abs(sum(float(v[-1]) for v in entries)-float(head.split()[0]))<1e-5
        for v in entries:
            if v[0] not in local:
                v[0],v[1]=v[1],v[0]
            assert v[0] in local
            caps.append(v)
    coupling=Counter()
    for v in caps:
        if len(v)==3 and v[1] in nodes:
            coupling[v[0],v[1],v[2]]+=1
        elif float(v[-1])>0:
            lines.append(f'Cvt{len(lines)} {nodes[v[0]]} 0 {v[-1]}p')
    for (a,b,value),n in coupling.items():
        assert coupling[b,a,value]==n
        if a<b:
            lines.append(f'Cvt{len(lines)} {nodes[a]} {nodes[b]} {float(value)*n:.14g}p')
    return '\n'.join(lines)

def deck(root,rc,code,cm,swap=False):
    sl=wrx_flow.parse_spice(root/'slicer.rc.spice')
    dac=wrx_flow.parse_spice(root/'vthdac.ext.spice')
    select={f'e{k}':1+(k//2 ^ int(swap)) for k in range(4)}
    trims={f'e{k}':dict(n0=1,n1=0,n2=1) for k in range(4)}
    body,_=sims._slicer_body(sl,1e-9,0,cm,trims,3.3,ramp=(-.25,.25,1e-7),aux=select)
    body=[s for s in body.splitlines() if not s.startswith(('VVT','VIP ','VIN '))]
    codes={'A':code,'B':255-code}
    m=dict(VDD_WIRE_SW='vdd',VSS='0',vth_en='vdd')
    for k,v in codes.items():
        for bit in range(8):
            m[k+str(bit)]='vdd' if v&(1<<bit) else '0'
    for p in ('VTAP','VTAN','VTBP','VTBN'):
        m[p]='src_'+p.lower()
    body+=['.include vthdac.ext.spice',sims.inst(dac,m,'XDAC'),rc]
    ports,=re.findall(r'^\.subckt pt_wrx_cap (.*)$',(root/'wrx_cap.ext.spice').read_text().replace('\n+',' '),re.M)
    controls=dict(VDD='vdd',VSS='0',CKP0='ck0',RCS='vdd',EN='en',PSEL0='vdd',PSEL1='0',PSEL2='0',B1='vdd',B2='0',SLIPP='0',SLIPM='0')
    assert 'WSTB' in ports and 'WCLK40' not in ports
    body+=['.include wrx_cap.ext.spice','VLDE lde 0 PULSE(0 3.3 5.3n 30p 30p 1.97n 40n)',
           'XCAP '+' '.join(controls.get(p,p.lower()) for p in ports.split())+' pt_wrx_cap']
    body+=[f'C{n}{i} {n}{i} 0 20f' for n in ('dw','ew') for i in range(20)]
    levels=[-400,-250,0,250,400] if code in (0,255) else [-20,-2,0,2,4,6,8,10,12,14,20]
    points=[(0,levels[0])]
    for i,v in enumerate(levels):
        t=30+20*i
        points.extend([(t,v),(t+19.9,v)])
    for label,sign in [('p',1),('n',-1)]:
        pairs=' '.join(f'{t}n {cm+sign*v/2000:.8f}' for t,v in points)
        body.append(f'VI{label} in{label} 0 PWL({pairs})')
    cols=['inp','inn','vtap','vtan','vtbp','vtbn',*sims.SAMPLERS,*(f's{k}' for k in range(8)),'wstb',*(f'{n}{k}' for n in ('dw','ew') for k in range(20))]
    body.append('.save '+' '.join(f'v({n})' for n in cols))
    ctl='\n'.join([f'tran 15p {30+20*len(levels)}n','set wr_singlescale','wrdata tran.txt '+' '.join(f'v({n})' for n in cols),'quit'])
    return sims.deck(sl,'slicer.rc.spice','\n'.join(body),ctl,title='wired DAC transfer'),dict(cm=cm,trims=trims,codes=codes,select=select,levels=levels,cols=cols)

if __name__=='__main__':
    root=Path(sims.__file__).parent/'generated'
    spef=Path(sys.argv[1])
    rc=network(spef)
    image='sha256:490e0fc74972de2e995f1fd70e4ae3ed7f4a7457e1d922a999e270d7ec0460d7'
    for code in map(int,sys.argv[3:]):
        cm=float(sys.argv[2])
        work=Path(f'cm{cm}-{code}').resolve()
        work.mkdir()
        text,meta=deck(root,rc,code,cm)
        (work/'bench.cir').write_text(text)
        for name in ('vthdac','slicer'):
            shutil.copy(root/('slicer.rc.spice' if name=='slicer' else 'vthdac.ext.spice'),work)
        shutil.copy(root/"wrx_cap.ext.spice",work)
        paths=[spef,Path(__file__),*work.glob('*.spice'),work/'bench.cir',root/'slicer.gds',root/'vthdac.gds']
        hashes={p.name:sha(p) for p in paths}
        (work/'inputs.json').write_text(json.dumps(dict(meta=meta,inputs=hashes,image=image),indent=2)+'\n')
        subprocess.run(['docker','run','--rm','--network','none','--cpus','1','--memory','3g','--memory-swap','3g','-e','OMP_NUM_THREADS=1','--entrypoint','/bin/sh','-v',f'{work}:/work','-w','/work',image,'-c','/foss/tools/bin/ngspice -b bench.cir > run.log 2>&1'],check=True)
        assert all(sha(p)==hashes[p.name] for p in paths)
        assert 'aborted' not in (work/'run.log').read_text() and (work/'tran.txt').is_file()
        print(work,sha(work/'tran.txt'),flush=True)
