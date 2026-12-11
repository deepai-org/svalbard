"""Read all five release marker databases and compare the complete raw LVS record with v8."""
import gzip
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
from check_k4 import digest, require


def read(bundle, baseline):
    data=lambda f:json.loads(f.read_text())
    sha=digest(bundle/'pt_chip_top.gds')
    summary=data(bundle/'summary.json')
    require(sha==summary['input_sha256']=='67dd90ed358ef922c1458919d703690c8a210e3614363bb5b87cb9808710c7a8','wired stream')
    require(summary['completed'] and summary['exit_code']==0 and len(summary['steps'])==17 and
            all(x['finished'] for x in summary['steps']), 'steps')
    metrics=['klayout__density_error__count','klayout__zero_area_polygons__count','klayout__antenna_error__count',
             'magic__drc_error__count','klayout__drc_error__count']
    require(summary['metrics']==dict.fromkeys(metrics,0),'metrics')
    categories={}
    files=[bundle/f for f in ('pt_chip_top.gds','summary.json','signoff.json','lvs.json','exit_code','precheck.log')]
    for step,minimum in [(7,1),(9,51),(11,24),(13,0),(15,737)]:
        path,=bundle.glob(f'{step:02d}-*.lyrdb.gz')
        files.append(path)
        root=ET.fromstring(gzip.decompress(path.read_bytes()))
        require(root.tag=='report-database' and len(root.findall('items'))==1 and not root.findall('.//item')
                and len(root.find('items'))==0, path.name)
        categories[path.name]=len(root.findall('.//category'))
        require(categories[path.name]>=minimum,'category coverage')
        if step!=13:
            require(root.findtext('cells/cell/name')=='pt_chip_top','top')
    current=data(bundle/'lvs.json')
    prev=data(baseline/'lvs.json')
    for x in (current,prev):
        for field in ('extract_s','total_s'):
            del x[field]
    require(current==prev,'raw LVS differs from v8')
    require(current['instances_bound']==295 and current['instances_in_ref_not_bound']==[] and
            current['nets_with_bound_pins']==current['ref_nets']==1183,'binding')
    findings=current['findings']
    require(len(findings)==8 and all(r['pieces']==1 and not r['not_connected'] for r in findings),'open or split')
    shorts={r['net']:r['shorted_to'] for r in findings if r['shorted_to']}
    require(shorts=={'VDD':['digital.?VDD'],'VSS':['digital.?VSS','pad_wire_tx.?DNV0.SUB|DNV1.SUB',
             'pad_wire_tx.?DPV0.SUB|DPV1.SUB']},'unexpected short')
    checks={r['check']:r for r in data(bundle/'signoff.json')['checks']}
    for key in ('lvs_name','lvs_bb','shortcheck','check_conn','drc_main','antenna'):
        require(checks[key]['status']=='pass' and all(checks[key]['gates'].values()),key)
    return dict(files={f.name:digest(f) for f in files},baseline_lvs=digest(baseline/'lvs.json'),categories=categories,
                metrics=summary['metrics'],raw_lvs_pass=current['pass'],klayout_compare=current['klayout_compare'],
                raw_equal_v8_except_time=True,ref_nets=1183,bound=295,short_labels=shorts,
                gates={n:checks[n]['gates'] for n in ('lvs_name','lvs_bb','shortcheck')})


if __name__=='__main__':
    print(json.dumps(read(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
