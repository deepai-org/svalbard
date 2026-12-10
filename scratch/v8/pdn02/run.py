import sys,json,os
from pathlib import Path
sys.path.insert(0, os.environ['PDN_MODEL_DIR'])
chip=sys.argv[1].split('=')[1]
src=Path(os.environ['PDN_RELEASE_RUN'])
os.environ['PDN_ASSEMBLY']='1'
os.environ['PDN_ASM_DIR_'+chip]=str(src)
import chipcfg as cfg
cfg.apply()
import model as m
d=json.loads((src/'place.json').read_text())
lumps=[]
for name,block in d['blocks'].items():
 if block.get('kind')=='decap_array':
  cap=d['decap_cells'][block['cell']]['mos_pF']*1e-12
  assert min(d['decap_hookup'][name][p] for p in ('VDD','VSS'))>0
  x,y,r,t=block['bbox']
  lumps.append(((x+r)/2,(y+t)/2,cap,cfg.TAU_TILE/cap))
assert abs(sum(c for x,y,c,r in lumps)*1e12-d['decap_pF'])<0.1
assert d['grid_mim']['nF']==0
# Retain E8/E12 load spectra and package assumptions; replace the external grid
# resistance with the released orientation and regional coverage per supply.
m.DIG[:] = d['blocks']['digital']['bbox']
for name, block in d['blocks'].items():
 if name in m.RECTS:
  m.RECTS[name] = block['bbox']
base_pset = cfg.pset
def as_built_pset(sel):
 p = base_pset(sel)
 def coverage(x, y, net, model_layer):
  ix = min(2, int(3*(x-m.CORE[0])/(m.CORE[2]-m.CORE[0])))
  iy = min(2, int(3*(y-m.CORE[1])/(m.CORE[3]-m.CORE[1])))
  horizontal = model_layer == 'Metal4'
  layer = d['grid']['horizontal' if horizontal else 'vertical']
  model_rs = p['Rs_m34' if horizontal else 'Rs_m5']
  actual_rs = p['Rs_m5' if layer == 'Metal5' else 'Rs_m34']
  return d['pdn_regions_pct']['SMN'[iy]+'WCE'[ix]][net.upper()+'_'+layer]/100 * model_rs/actual_rs
 p['cov_region'] = coverage
 # model uses two M4 conductors; equivalent conductance for 14um M4+M5
 p['ring_core_w'] = p['core_ring_w'] = 7*(1+p['Rs_m34']/p['Rs_m5'])
 return p
cfg.pset=as_built_pset
cfg.plan=lambda:list(lumps)
import e8_decap as e8,e12_transient as e12
out=Path(os.environ['PDN_RESULTS'])
def save(tag,result):
 (out/(chip+'-'+tag+'.json')).write_text(json.dumps(result,indent=1))
save('ripple',e8.evaluate(lumps))
for sel,mm in [('pess',2.4),('pess',3.5),('nom',2.4)]:
 save(f'{sel}-{mm}',e12.run(sel,mm))
