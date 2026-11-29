# lvs stage: add the decap arrays (kl_place 'decap' masters, not conn instances) to the reference netlist, so LVS checks
# their VDD / VSS like any block: one black-box subckt per decap cell (pins VDD VSS), one X per placed instance on the
# chip VDD / VSS.   python3 lvs_decap.py <ref.spice> <manifest.json>
import json, sys
ref, mf = sys.argv[1], sys.argv[2]
man = json.load(open(mf))
dec = [i for i in man['instances'] if i.get('kind') == 'decap_array']
L = open(ref).read().split('\n')
if any(l.startswith('* lvs_decap') for l in L): sys.exit(0)
top = next(k for k, l in enumerate(L) if l.startswith('.subckt pt_chip_top '))
end = next(k for k in range(top, len(L)) if L[k].strip() == '.ends')
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import common as C
NM = getattr(C, 'DECAP_NETS', {})
L[end:end] = [f'X{i["name"]} {NM.get(i["name"], {}).get("VDD", "VDD")} {NM.get(i["name"], {}).get("VSS", "VSS")} {i["cell"]}' for i in dec]
L[top:top] = ['* lvs_decap: decap arrays (assembly-drawn, kl_place / decap_blk.py)'] + [x for c in sorted({i['cell'] for i in dec}) for x in (f'.subckt {c} VDD VSS', '.ends', '')]
open(ref, 'w').write('\n'.join(L))
print('lvs_decap: added', len(dec), 'decap instances')
