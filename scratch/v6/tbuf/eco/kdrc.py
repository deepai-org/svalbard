import sys,os,json
sys.path.insert(0,'/home/ubuntu/svalbard-v6a-tb/projects/programmable_transceiver_platform/integration/signoff/precheck')
import block_drc as B
B.BASE=[x if x!='28g' else '8g' for x in B.BASE]
gds=os.path.abspath(sys.argv[1]); wd=os.path.abspath(sys.argv[2]); os.makedirs(wd,exist_ok=True)
r={d:B.kl('P',gds,(sys.argv[3] if len(sys.argv)>3 else 'buffer_compensated_flat'),d,wd) for d in ('main','antenna')}
json.dump(r,open(wd+'/kldrc.json','w'),indent=1); print(json.dumps(r))
