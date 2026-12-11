"""Reconcile K2 NOINST warnings against separate GDS extractions on the RF candidate."""
import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import subprocess


def require(value, reason):
    if not value:
        raise ValueError(reason)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def smoke(text):
    lines = text.replace('\n+', ' ').splitlines()
    ports = {t[1]: t[2:] for t in map(str.split, lines) if t and t[0].lower() == '.subckt'}
    result = {}
    for line in lines:
        if not line.startswith('X'):
            continue
        name, *nets, master = line.split()
        if master not in ports:
            continue
        for pin, net in zip(ports[master], nets, strict=True):
            key = name[1:] + '.' + pin
            require(key not in result, 'duplicate ' + key)
            result[key] = net
    return result


def audit(nets, report, probes, layout):
    require(report['chip']=='rf' and report['neg']=='' and report['result']=='PASS' and not report['fails'], 'K2 result')
    missing = {'VDD__HK50':'atb1_leaf46.VDD', 'VDD__HK54':'atb1_leaf52.VDD', 'VSS__HK249':'txmix_q.VSS'}
    intended = {n:{'.'.join(pair) for pair in v['ends']} for n,v in nets.items() if v['cls'] in ('hook','supply')}
    require(set(intended)-set(probes)==set(missing), 'coverage')
    groups = {}
    for net,pins in intended.items():
        domain = net.split('__')[0]
        if net in missing:
            pin = missing[net]
            require(pin in pins and layout.get(pin)==domain, 'missing hook ' + pin)
            continue
        row = probes[net]
        require(row['connected'] and len(row['common'])==1 and set(row['pins'])==pins, net)
        ident = tuple(row['common'][0])
        require(ident[0]=='pt_chip_top' and groups.setdefault(domain,ident)==ident, 'split '+domain)
        for pin, found in row['pins'].items():
            require(found==row['common'], 'wrong terminal '+pin)
    require(len(set(groups.values()))==len(groups)==10, 'rail short')
    switches=report['island_switches']
    require(set(switches)=={k for k in groups if k.startswith('RAIL_')}, 'islands')
    labels=set()
    for rail, names in switches.items():
        nodes=[layout.get(sw+'.VISL') for sw in names]
        require(nodes and len(set(nodes))==1 and nodes[0] not in (None,'VSS','VDD'), rail)
        require(all(layout.get(sw+'.VDD')=='VDD' for sw in names), 'island source')
        load={p for p in intended[rail] if not p.startswith(('pdn.', 'antd_', 'isw_'))}
        require(load and all(layout.get(pin)==nodes[0] for pin in load), 'load '+rail)
        labels.add(nodes[0])
    require(len(labels)==7, 'smoke rail short')
    warnings = {}
    for line in report['warn']:
        match = re.fullmatch(r'UNVERIFIED (?:hook )?(\S+) (\S+) \(NOINST\)',line)
        require(match, line)
        net,pin = match.groups()
        require(pin not in warnings and pin in intended[net] and pin in probes[net]['pins'], line)
        if net.startswith('RAIL_'):
            require(re.fullmatch(r'antd_\d+\.A',pin) and net in switches, line)
        else:
            require(layout.get(pin)==net.split('__')[0], 'smoke '+line)
        warnings[pin]=net.split('__')[0]
    counts=Counter(warnings.values())
    require(len(warnings)==173 and counts['VDD']==33 and counts['VSS']==133 and
            all(counts[k]==1 for k in groups if k.startswith('RAIL_')), 'warnings')
    return dict(domains=sorted(groups), warnings=counts, terminal_groups=len(intended)-len(missing),
                raw_smoke_only=missing, diode_pins={p:n for p,n in warnings.items() if p.startswith('antd_')})


def main(root):
    for directory, manifests in [(root,['routed-ports-input.sha256','verified-ports.sha256',
                    'transforms/rf-pinned.sha256','killers/supply/inputs.sha256']),
                    (root/'release-stream',['early-filled-check/probe-input.sha256'])]:
        subprocess.run(['sha256sum','--quiet','-c',*manifests],cwd=directory,check=True)
    files = ['nets.json','killers/supply/k2_rf_real.json','transforms/rf-pinned/extract/layout.spice',
             'pin-probes.json','release-stream/early-filled-check/pin-probes.json',
             'chip/pt_chip_top.gds','release-stream/fill/analog_filled.gds','probe-pins.json']
    hashes = {f:digest(root/f) for f in files}
    read = lambda f:json.loads((root/f).read_text())
    nets,report = map(read,files[:2])
    layout = smoke((root/files[2]).read_text())
    results = {}
    for name,path in zip(('raw','filled'),files[3:5]):
        probes = read(path)
        results[name] = audit(nets,report,probes,layout)
        for fault in ('hook','diode','short','smoke','switch','missing'):
            bad = deepcopy(probes)
            other = layout.copy()
            if fault=='hook':
                bad['VSS__HK316']['pins']['io_bidir_39.CS']=bad['RAIL_pll']['common']
            elif fault=='diode':
                del bad['RAIL_pll']['pins']['antd_91.A']
            elif fault=='short':
                for key in ('common','pins'):
                    if key=='common':
                        bad['RAIL_pll'][key]=bad['RAIL_debug'][key]
                    else:
                        bad['RAIL_pll'][key]=dict.fromkeys(bad['RAIL_pll'][key],bad['RAIL_debug']['common'])
            elif fault=='switch':
                other['isw_rf_rx.VISL']='VDD'
            elif fault=='smoke':
                other['io_bidir_39.CS']='VDD'
            else:
                del other['txmix_q.VSS']
            try:
                audit(nets,report,bad,other)
            except ValueError as error:
                results[name].setdefault('controls',{})[fault]=str(error)
            else:
                raise ValueError('accepted '+fault)
    require(results['raw']==results['filled'], 'stream difference')
    print(json.dumps(dict(hashes=hashes,results=results),indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    main(parser.parse_args().root.resolve())
