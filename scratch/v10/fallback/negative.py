"""Exercise rejection on copies of the metadata. No release files are modified."""
from review import pins,release_checks
import json,sys,tempfile,shutil
from pathlib import Path

def test(root,chip):
    bundle=root/('pt_'+chip)/'v9'
    pin=pins[chip]
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        for name in ('source.txt','signoff.json','summary.json','LEDGER.md'):
            shutil.copyfile(bundle/name,d/name)
        release_checks(d,chip,pin)
        def reject(name,edit,reason):
            out=d/name
            original=out.read_bytes()
            data=json.loads(original)
            edit(data)
            out.write_text(json.dumps(data))
            try:release_checks(d,chip,pin)
            except ValueError as e:
                if str(e)!=reason:raise
            else:raise RuntimeError('accepted '+reason)
            finally:out.write_bytes(original)
        reject('summary.json',lambda o:o.update(input_sha256='0'*64),'precheck failed or input mismatch')
        reject('summary.json',lambda o:o['steps'].pop(),'precheck steps incomplete')
        reject('summary.json',lambda o:o['metrics'].update(magic__drc_error__count=1),'precheck metrics changed')
        reject('signoff.json',lambda o:o.update(gds_sha256=pin),'signoff input mismatch')
        reject('signoff.json',lambda o:o['checks'].pop(),'signoff gate set or result changed')
        reject('signoff.json',lambda o:o['checks'][0]['gates'].update({'findings 0':False}),'signoff detail changed')
        print(chip,'six corrupt report controls rejected')

if __name__=='__main__':
    for chip in pins:test(Path(sys.argv[1]),chip)
