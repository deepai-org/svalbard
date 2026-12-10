"""Assemble complete drawn RF paths into a fresh DEF, preserving untouched net records."""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('base_def',type=Path)
p.add_argument('paths',type=Path)
p.add_argument('out',type=Path)
p.add_argument('--ndr-from',type=Path,help='source of SIGW rules for an unrouted input DEF')
p.add_argument('--rails',type=Path,help='four completed rail trees on the same placement')
args=p.parse_args()
if args.base_def.resolve()==args.out.resolve():p.error('output must be distinct')
source=args.base_def.read_text()
if args.ndr_from:
    if '\nNONDEFAULTRULES ' in source:raise ValueError('input already has NDR declarations')
    template=args.ndr_from.read_text().split('\nNONDEFAULTRULES ',1)[1].split('\nEND NONDEFAULTRULES',1)[0]
    names=['SIGW','SIGW_LNA']+(['WIDE'] if args.rails else [])
    rules=[re.search(r'(?ms)^\s*- '+name+r'\s*\n[^;]+;',template)[0] for name in names]
    source=source.replace('\nCOMPONENTS ',f'\nNONDEFAULTRULES {len(names)} ;\n'+'\n'.join(rules)+'\nEND NONDEFAULTRULES\nCOMPONENTS ',1)
with tempfile.TemporaryDirectory() as directory:
    prior=Path(directory)/'base.def'
    prior.write_text(source)
    for net in ('LNA_SRC_N','LNA_SRC_P','RF_RX_P','RF_RX_N','LNA_TANK_N','LNA_TANK_P','LNA_TAIL','LNA_VTK'):
        files=sorted(args.paths.glob(net+'*.json'))
        count=2 if net in ('LNA_TAIL','LNA_VTK') else 1
        if len(files)!=count or not all('path' in json.loads(f.read_text()) for f in files):
            raise ValueError(f'incomplete drawn path for {net}')
        dest=Path(directory)/(net+'.def')
        subprocess.run([sys.executable,str(Path(__file__).with_name('apply_signal.py')),str(prior),
                        str(files[0]),str(dest),'--branches',*map(str,files[1:])],check=True)
        prior=dest
    if args.rails:
        summary=json.loads((args.rails/'status.json').read_text())
        for net in ['RAIL_rf_tx','RAIL_rf_rx','RAIL_conv','RAIL_debug']:
            if not summary[net]['complete']:raise ValueError(f'incomplete supply {net}')
            files=sorted((args.rails/net).glob('branch-*.json'))
            dest=Path(directory)/(net+'.def')
            subprocess.run([sys.executable,str(Path(__file__).with_name('apply_signal.py')),str(prior),
                            str(files[0]),str(dest),'--branches',*map(str,files[1:])],check=True)
            prior=dest
    args.out.write_bytes(prior.read_bytes())
