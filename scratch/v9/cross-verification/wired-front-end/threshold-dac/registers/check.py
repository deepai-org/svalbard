"""Check wired register behavior and 105 control connections in the routed DEF."""
from pathlib import Path
import hashlib,json,re,subprocess,sys,tempfile

if not __debug__:
    raise RuntimeError('Assertions required')
here=Path(__file__).resolve().parent
rtl=here.parents[5]/'projects/programmable_transceiver_platform/rtl'
binding=json.loads((here.parents[2]/'wired-review/loop/binding.json').read_text())

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def parse(lines):
    actual={}
    for line in lines:
        name=line.split()[1]
        pins=[(cell,pin) for cell,pin in re.findall(r'\( (\S+) (\S+) \)',line)
              if not re.fullmatch(r'antd_\d+',cell)]
        assert len(pins)==2 and ('digital',name) in pins and name not in actual
        pins.remove(('digital',name))
        actual[name]=pins[0]
    expected={'c_vthdac_en':('vthdac','vth_en')}
    for lane in ('d','e'):
        for i in range(4):
            for j,bit in enumerate('p0 p1 p2 n0 n1 n2 f0 f1 f2 f3'.split()):
                expected[f'c_slicer_trim_{lane}{i}[{j}]']=('slicer',f'trim_{lane}{i}_{bit}')
    for i in range(4):
        for bit in range(2):
            expected[f'c_slicer_vsel_e{i}[{bit}]']=('slicer',f'vsel_e{i}_{bit}')
    for side in 'ab':
        for bit in range(8):
            expected[f'c_vthdac_{side}[{bit}]']=('vthdac',side.upper()+str(bit))
    assert actual==expected and len(actual)==105

sources=[here/'test.sv',*(rtl/name for name in ('pt_regfile.sv','pt_ctl_decode.sv','pt_regmap_defs.svh','pt_regmap_fields.svh'))]
report=here/'pins.json'
def_sha=binding['inputs']['route/routed.def']
if len(sys.argv)==2:
    src=Path(sys.argv[1])
    assert digest(src)==def_sha
    lines=[row.strip() for row in src.read_text().splitlines()
           if re.match(r'\s*- c_(vthdac|slicer_(trim|vsel))',row)]
    parse(lines)
    if not report.exists():
        report.write_text(json.dumps(dict(def_sha=def_sha,lines=lines,inputs={p.name:digest(p) for p in sources}),indent=2)+'\n')
    assert json.loads(report.read_text())['lines']==lines
data=json.loads(report.read_text())
assert data['def_sha']==def_sha and data['inputs']=={p.name:digest(p) for p in sources}
rows=data['lines']
parse(rows)
for bad in (rows[1:],[v.replace('trim_e1_n0','trim_e1_n1') for v in rows]):
    try:
        parse(bad)
    except AssertionError:
        continue
    raise RuntimeError('bad control mapping escaped')
print('105 DEF controls checked, missing net and crossed trim rejected',flush=True)
with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)/'test.vvp'
    subprocess.run(['iverilog','-g2012','-I',rtl,'-s','test','-o',out,*sources[:3]],check=True)
    subprocess.run(['vvp',out],check=True)
