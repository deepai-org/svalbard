"""Verify routed carrier sweep against the release layout and replay normalized gains."""
from pathlib import Path
import gzip
import json
import math
import re
import subprocess
import sys
import tempfile

if not __debug__:
    raise RuntimeError('Assertions required')
here = Path(__file__).resolve().parent
tools = here.parent
sys.path.insert(0,str(tools))
from compare_loaded_stages import checked_trace, digest

def read(path):
    return json.loads(path.read_text())

release = tools.parent/'rf-placement/spacing-eco/review/release'
lo = read(release/'lo-summary.json')['inputs']
tx = read(release/'fill/tx-model-provenance.json')
assert tx['stream_sha256']==lo['analog_filled.gds']
loads = read(here/'tx-route-loads.json')
assert loads['routed_def_sha256']==lo['routed.def'] and loads['spef_sha256']==lo['top_max.spef']
deps = {p:h for h,p in map(str.split,(here/'dependencies.sha256').read_text().splitlines())}
for name,block in tx['blocks'].items():
    h,=[sha for path,sha in deps.items() if Path(path).name==name+'.rc.spice']
    assert block['netlist_sha256']==h and not block['xor_area_dbu2']

def verify(root,level):
    trace=checked_trace(root,'trap',level)
    deck=(root/'carrier'/('tx-'+level+'.sp')).read_text()
    assert set(re.findall(r'^\.(?:include|lib) (\S+)',deck,re.M))==deps.keys()
    voltages=[]
    for leg in ('p','n'):
        voltage,=re.findall(r'^Vbbi'+leg+r' .* ([0-9.]+)\)?$',deck,re.M)
        voltages.append(float(voltage))
    assert math.isclose(voltages[0]-voltages[1],float(level),abs_tol=1e-12)
    assert math.isclose(sum(voltages),3.3,abs_tol=1e-12)
    lines=[line.split() for line in deck.splitlines() if line.startswith(('R_','C1_','C2_'))]
    route={label:(x,y,float(v)) for label,x,y,v in lines}
    assert len(route)==len(lines)
    for name,row in loads['loads'].items():
        if name.startswith(('DACI_','DACQ_')):
            continue
        x,y,resistance=route.pop('R_'+name)
        assert math.isclose(resistance,row['series_ohm'],rel_tol=1e-9)
        half=row['total_shunt_fF']*.5e-15
        if half:
            for i,node in enumerate((x,y),1):
                a,b,value=route.pop('C'+str(i)+'_'+name)
                assert a==node and b=='0' and math.isclose(value,half,rel_tol=1e-9)
    assert not route
    return trace

def replay():
    report=read(here/'stages.json')
    assert report['candidate_solver']=='trap'
    assert report['routed_inputs']=={'top_max.spef':lo['top_max.spef'],'tx-route-loads.json':digest(here/'tx-route-loads.json')}
    baseline=tools/'v8-six-level-stage-probes.json'
    analyzer=tools/'carrier_phasors.py'
    assert digest(baseline)==report['v8_sha256'] and digest(analyzer)==report['analyzer_sha256']
    levels=['0','0.03','0.4','0.7','1.2','1.8']
    assert set(levels)==report['traces'].keys() and set(levels[2:])==report['levels'].keys()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/'carrier').symlink_to(here/'carrier')
        probes=root/'trap-sweep/probes'
        probes.mkdir(parents=True)
        for level in levels:
            for ext in ('json','sp'):
                f=probes.parent/('tx-'+level+'.'+ext)
                f.symlink_to(here/'trap-sweep'/f.name)
            wave=probes/(level+'.dat')
            wave.write_bytes(gzip.decompress((here/'trap-sweep/probes'/(wave.name+'.gz')).read_bytes()))
            assert verify(root,level)==report['traces'][level]
        v9=json.loads(subprocess.check_output([sys.executable,analyzer,probes,'--levels',*levels]))
    for level in levels[2:]:
        for key,values in [('v8',read(baseline)),('v9',v9)]:
            row=report['levels'][level][key]
            stages=values[level]['normalized_gains']
            assert row['stages'].keys()==stages.keys()
            for stage,fields in stages.items():
                for metric,val in fields.items():
                    assert abs(row['stages'][stage][metric]-val)<1e-8
            chain=sum(s['gain_change_dB'] for s in stages.values())
            assert abs(row['chain_gain_change_dB']-chain)<1e-8
            print(key,level,round(chain,3),'dB')

if __name__=='__main__':
    replay()
