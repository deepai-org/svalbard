"""Compose a v9-derived RF receiver screen with physical tap switches and real LO decode."""
from pathlib import Path
import gzip,hashlib,json,re,sys
here=Path(__file__).resolve().parent
repo=here.parents[2]
old=repo/'scratch/v9/cross-verification/rf-spacing-adc'
analog=repo/'projects/programmable_transceiver_platform/analog'
startup=here.parent/'rf-startup'

def digest(data):
    return hashlib.sha256(data).hexdigest()

def build(out,lo,stimulus,phase):
    assert lo in ['cml','passive','ideal']
    assert phase in ['op','screen','settled']
    sense={'plus':1,'minus':-1,'mute':0}[stimulus]
    matched=old/'distributed/matched-max'
    parent=old/'ideal/candidate.spice' if lo=='ideal' else matched/'contact.spice'
    hashes={Path(name).name:h for h,name in map(str.split,(matched/'inputs.sha256').read_text().splitlines())}
    hashes['candidate.spice']='730218164f20be030dfa2241d3bab39b53d2f1269f0af26a89853fe61b9b06b7'
    assert digest(parent.read_bytes())==hashes[parent.name]
    rtl=startup/('receiver-passive.json' if lo=='passive' else 'receiver-cml.json')
    pins=json.loads(rtl.read_text())[0]['samples'][-1]
    assert pins['step']=='RX' and (pins['lo_ext'],pins['lo_int'],pins['lo_cmlsel'],pins['qvco_en'])==(1,int(lo!='passive'),int(lo!='passive'),0)
    assert pins['bbfilter_inj']==pins['bb_tap_inj_en']==pins['bbfilter_rx_direct']==0
    assert pins['cs']==8 and pins['hf_en']==pins['adc_ilen']==pins['hf']==1
    assert pins['bbfilter_i_gain']==pins['bbfilter_q_gain']==4
    files=[parent,rtl,Path(__file__)]
    meta=dict(lo=lo,stimulus=stimulus,phase=phase,sense=sense,
              image=json.loads((startup/'rcx/cdr.json').read_text())['report']['image'].split()[0])
    out.mkdir()
    def add(name):
        paths=[here/name,old/name,analog/'converters/generated'/name,
               analog/'pads/generated/stress-safe-families/rf-pair'/name]
        path=next((f for f in paths if f.is_file()),None)
        data=path.read_bytes() if path else gzip.decompress((here/'models'/(name+'.gz')).read_bytes())
        assert digest(data)==hashes[name],name
        (out/name).write_bytes(data)
    deck=[]
    pdk='/foss/pdks/gf180mcuD/libs.tech/ngspice/'
    for line in parent.read_text().splitlines():
        if line.startswith('.save '):break
        if line.startswith('Vinj'):continue
        if line.startswith('Bs '):
            line=f'Bs s 0 V={.0282842712474619*abs(sense)}*sin(2*pi*{2400+5*sense}meg*time)'
        if line.startswith(('VINT ','VCSL ')) and lo=='cml':
            assert line.endswith(' 0 0')
            line=line[:-1]+'3.3'
        if line.startswith(('.include ','.lib ')):
            oldpath=line.split()[1]
            name=Path(oldpath).name
            if name.endswith('.ngspice'):
                line=line.replace(oldpath,pdk+name)
            else:
                add(name)
                line=line.replace(oldpath,name)
        deck.append(line)
    assert not any(line.startswith('Vinj') for line in deck)
    if lo!='ideal':
        for cmd,key in [('VINT','lo_int'),('VCSL','lo_cmlsel'),('VEXT','lo_ext')]:
            source,=[line.split() for line in deck if line.startswith(cmd+' ')]
            assert float(source[3])==pins[key]*3.3
    tap=analog/'rf_rx/generated/bb_tap.ext.spice'
    (out/tap.name).write_bytes(tap.read_bytes())
    deck.append('.include '+tap.name)
    raw=gzip.decompress((repo/'scratch/v9/rf-tx/tx-spacing-eco/top_max.spef.gz').read_bytes()).decode()
    meta['spef']=digest(raw.encode())
    assert meta['spef'].startswith('c9e921ee')
    analog_nodes=['s','lip','lin','rfo_p_mx','rfo_n_mx','xi.x_p','xi.x_n','lqp','lqn','rfq_p_mx','rfq_n_mx','xq.x_p','xq.x_n']
    codes={'clk':'CONV_CLK_C'}
    for ch in 'iq':
        p=ch.upper()
        stem='BB'+p
        deck.append(f'Xtap{p} {stem}_OBS_P {stem}_OBS_N pad{p}p pad{p}n {stem}_INJ_P {stem}_INJ_N tib{p} VSS VSS VSS tnb{p} RAIL_rf_rx VSS pt_bb_tap')
        for leg in 'PN':
            node=stem+'_INJ_'+leg
            idx,=re.findall(r'^(\*\d+) '+node+'$',raw,re.M)
            net=raw.split('*D_NET '+idx+' ')[1].split('*END')[0]
            assert 'pt_bb_tap' in net and 'pt_bbfilter_'+ch in net
            deck.append(f'Cinj{p}{leg} {node} VSS {net.split()[0]}p')
            analog_nodes.extend([stem+'_RX_'+leg+'_drv',stem+'_RX_'+leg+'_rcv',node])
            codes[ch+leg.lower()]='ADC'+p+'_'+leg+'_rcv'
        for bank in 'ab':
            label='x'+ch+'.sample_'+bank
            codes[label]='xadc_'+ch+'.sample_'+bank
            suffix='' if bank=='a' else 'b'
            for f in ['done','overload',*['code'+str(i) for i in range(10)]]:
                name=f.replace('overload','ovl')
                node=name[:4]+suffix+'['+name[4]+']' if f.startswith('code') else name+suffix
                key=f[:4]+suffix+f[4:] if f.startswith('code') else f+suffix
                codes[ch+'_'+key]='ADC'+p+'_'+node.upper()
    meta.update(analog_nodes=analog_nodes,codes=codes)
    def expr(nodes,quote=False):
        return ' '.join('v("'+name+'")' if quote and '[' in name else 'v('+name+')' for name in nodes)
    # Keep separate output files below the per-file limit. Interpolation is
    # only for storage. The transient solver has an 8 ps maximum step.
    deck.extend(['.save '+expr([*analog_nodes,*codes.values()]),'.control','set num_threads=1','set wr_singlescale'])
    if phase=='op':
        deck+=['op','wrdata tran.txt v(BBI_INJ_P) v(BBI_INJ_N) v(BBQ_INJ_P) v(BBQ_INJ_N)']
    else:
        offset=1000 if phase=='settled' else 0
        deck+=['option interp',f'tran 8p {895+offset}n {offset}n 8p',
               'wrdata tran.txt '+expr(codes.values(),True),
               'wrdata analog.txt '+expr(analog_nodes,True)]
    deck+=['quit','.endc','.end']
    (out/'tb.cir').write_text('\n'.join(deck)+'\n')
    meta['hashes']={f.name:digest(f.read_bytes()) for f in [*files,*sorted(out.iterdir())]}
    (out/'inputs.json').write_text(json.dumps(meta,indent=2)+'\n')

if __name__=='__main__':build(Path(sys.argv[1]),*sys.argv[2:])
