"""Exercise release.sh directory selection in an isolated repo with stubbed EDA commands."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,tempfile

if not __debug__:raise RuntimeError('assertions required')
rel=Path('projects/programmable_transceiver_platform/integration/release')
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    dest=root/rel
    dest.mkdir(parents=True)
    script=dest/'release.sh'
    shutil.copyfile(Path(__file__).resolve().parents[3]/rel/'release.sh',script)
    def stub(path,body):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text('#!/bin/bash\nset -eu\n'+body+'\n')
        path.chmod(0o700)
    sign=dest.parent/'signoff'
    stub(dest.parents[1]/'verification/chip_smoke/signoff_hook.sh','mkdir "$3"; echo "{}" > "$3/summary.json"')
    stub(sign/'fill/run_fill.sh','''cd "$SIGNOFF_RUN"; mkdir fill
cp chip/pt_chip_top.gds fill/analog_filled.gds
touch fill/analog_{fill.log,ko.json,stripped.assert.json}''')
    stub(sign/'precheck/run_precheck.sh','''mkdir "$3"
echo 0 > "$3/exit_code"
echo 'Precheck successfully completed' > "$3/precheck.log"
echo '{}' > "$3/summary.json"
if [[ -n ${SIMULATE_RACE:-} ]]; then mkdir "$SIMULATE_RACE"; fi''')
    (sign/'precheck/summarise.py').touch()
    (sign/'precheck/Makefile').touch()
    (dest/'errata.py').write_text('import sys;print(sys.argv[2])')
    run=root/'trial'
    for d in ('chip','signoff','lvs/chip'):(run/d).mkdir(parents=True)
    (run/'lvs/chip/lvs.json').write_text('{}')
    (run/'chip/pt_chip_top.gds').write_bytes(b'fixture')
    (run/'signoff/signoff.json').write_text(json.dumps(dict(pass_=True,gds_sha256=hashlib.sha256(b'fixture').hexdigest())))
    for args in (['init','-q'],['add','.'],['-c','user.name=test','-c','user.email=test@example.invalid','commit','-qm','fixture']):
        subprocess.run(['git',*args],cwd=root,check=True)
    out=root/'release/pt_rf'
    for i in range(10):(out/f'v{i}').mkdir(parents=True)
    def attempt(version,rc,**extra):
        env=dict(PATH=os.environ['PATH'],HOME=tmp,RELEASE_VERSION=version,RELEASE_DIR=str(out.parent),PC_ENV=str(sign),**extra)
        r=subprocess.run(['bash',script,'rf',run],env=env,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        assert r.returncode==rc,(version,r.stdout)
    for bad in ('v9','11','v01','v11/../v9','../outside','v-2'):attempt(bad,2)
    (out/'v12').symlink_to(root/'missing')
    attempt('v12',2)
    attempt('v11',0)
    assert not (out/'v10').exists() and (out/'v11/ERRATA.md').read_text()=='v11\n'
    attempt('v11',2)
    attempt('v13',1,SIMULATE_RACE=str(out/'v13'))
    assert not list((out/'v13').iterdir())
    attempt('',0)
    assert (out/'v10/ERRATA.md').read_text()=='v10\n'
    print('Version selection, invalid names, existing paths, symlink, concurrent reservation and legacy numbering passed')
