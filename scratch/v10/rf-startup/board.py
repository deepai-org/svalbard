"""Retarget the archived accelerated control generators to 1 MHz SPI and B52 slew."""
from pathlib import Path
import gzip,hashlib,json,re,subprocess,sys
here=Path(__file__).resolve().parent

def events(path):
    rf=json.loads(path.read_text())[0]
    assert rf['chip']=='rf' and rf['trunk_enabled'] and not rf['early_external_lo']
    a,b,c=rf['samples'][5:8]
    assert (a['ring'],b['ring'],c['ring'])==(1,0,1)
    for item in [a,b,c]:
        assert item['dist']==item['ready']==item['tx']==item['hf_en']==1
        assert item['ring']==item['cdr']==item['bias']==item['pfd']
    return dict(trunk=a['trunk_on'],bypass=a['bypass_low'],tx=a['tx_on'],hf=a['hf_on'],
                start=a['last'],off=c['last']-c['off_ns'],restart=c['last'])

def build(dest,corner,kind):
    assert kind in ('rail','ramp','loaded')
    orig=here/'spi-replay.json'
    stim=here/'spi-board.json'
    old=events(orig)
    new=events(stim)
    assert new['restart']-new['off']==100500 and new['tx']-new['bypass']==244000
    script=here/('rail.py' if kind=='rail' else 'cold.py')
    subprocess.run([sys.executable,'-B',str(script),str(dest),corner],check=True)
    inp=dest/'inputs.json'
    info=json.loads(inp.read_text())
    deck=dest/'tb.cir'
    text=deck.read_text()
    # All absolute ns literals above 100 us in the source decks are SPI events
    # or delays relative to them. Older generators remain byte-replayable.
    mapping={}
    for event,shifts in dict(trunk=[0,1],bypass=[0,10],tx=[0,1,1000],hf=[0,1],
                             start=[-100,-1,0,.1,100,320],off=[0,100],restart=[0,100,25000]).items():
        for delta in shifts:mapping[old[event]+delta]=new[event]+delta
    def replace(m):
        ns=float(m[1])
        return (str(mapping[ns])+'n') if ns>100000 else m[0]
    text=re.sub(r'(?<![.\w])(\d+(?:\.\d+)?)n\b',replace,text)
    assert text.count('1u 0 11u ')==2
    text=text.replace('1u 0 11u ','1u 0 13u ').replace('11u 0 12u 10u','13u 0 14u 10u')
    assert '13u 3.' in text
    info['events_ns']=new
    info['board_case']=kind
    info['slew_us']=12
    if kind=='rail':
        text=text.replace('n 0 2u\n','n 0 5u\n')
    else:
        info['enable_ns']=new['start']
        assert '4p 4p 4p 16p' in text
        text=text.replace('4p 4p 4p 16p','12p 12p 12p 48p')
        if kind=='ramp':
            text=text.replace('.option method=gear','.option klu method=gear')
            rail=here/'evidence'/('board-rail-'+corner)
            data=gzip.decompress((rail/'tran.txt.gz').read_bytes())
            sha=hashlib.sha256(data).hexdigest()
            assert sha==json.loads((rail/'metrics.json').read_text())['sha256']
            assert new==json.loads((rail/'inputs.json').read_text())['events_ns']
            info['rail_trace']=sha
            info['feedback']=False
            info['load_model']=info.pop('Reg')
            lines=[]
            for line in text.splitlines():
                if line.startswith(('.include pt_pll_vreg2','BTX ','VLOAD ')):continue
                if line.startswith('XReg '):
                    for name,col in [('tx',2),('rx',3)]:
                        lines.append(f'V{name}rail {name} 0 PWL(')
                        for row in data.decode().splitlines():
                            terms=row.split()
                            lines.append(f'+ {terms[0]} {terms[col]}')
                        lines.append('+ )')
                else:lines.append(line)
            text='\n'.join(lines)+'\n'
    deck.write_text(text)
    for f in (orig,stim,script,deck,Path(__file__)):
        info['hashes'][f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
    inp.write_text(json.dumps(info,indent=2)+'\n')

if __name__=='__main__':build(Path(sys.argv[1]).resolve(),sys.argv[2],sys.argv[3])
