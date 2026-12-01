"""v1 publish of pt_ctle r5 / pt_rxselect r2 into analog/wired_rx/generated from the staged GDS.
publish.py <block> <staged gds> <negative-control old> <new>  (one Docker job at a time)
Steps: copy GDS -> gds_uniquify.publish_checked (KLayout precheck main + antenna, <block>-kldrc.json) -> read the published
GDS back from disk in Magic (DRC full, flat .mag, extraction) -> netgen LVS vs the netlists.py reference (verdict: unique AND
no property errors) -> parameter negative control (one non-parallel device changed in the reference: must fail)."""
import sys, os, json, shutil, subprocess, hashlib
from pathlib import Path
W = Path('/home/ubuntu/svalbard/projects/programmable_transceiver_platform/analog/wired_rx'); sys.path.insert(0, str(W))
sys.path.insert(0, str(W.parent))
import wrx_flow as f, gds_uniquify
f.DIGITAL_IMAGE = os.environ.get('CONV_DIGITAL_IMAGE', 'svalbard/librelane-gf180-guarded:2026.11')   # canary image is gone
_dk = f.docker
def _docker(image, workdir, command, **k):     # guarded image: tools under /foss/tools/bin, not on the non-login PATH
    return _dk(image, workdir, 'export PATH=/foss/tools/bin:$PATH; ' + command, **k)
f.docker = _docker
blk, stg, old, new = sys.argv[1:5]
top = f'pt_{blk}'
G = W / 'generated'; H = Path(__file__).resolve().parent / blk
if H.exists(): shutil.rmtree(H)
H.mkdir(parents=True)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
gds = G / f'{blk}.gds'; shutil.copy(stg, gds)
rec = dict(block=blk, top=top, staged_gds=str(stg), staged_gds_sha256=sha(stg), lvs_image=f.DIGITAL_IMAGE, magic_image=f.ANALOG_IMAGE)
rec['publish_checked'] = gds_uniquify.publish_checked(gds, blk, top, threads=1)
rec['gds_sha256'] = sha(gds)
src = W / f'{blk}.spice'; sub = f.parse_spice(src)
# reference = schematic + the generator's antenna diodes, as staged next to the GDS (<blk>.lvs_reference.spice)
shutil.copy(Path(stg).with_name(f'{blk}.lvs_reference.spice'), H / 'lvs_reference.spice')
shutil.copy(gds, H / 'in.gds')
(H / 'rb.tcl').write_text('\n'.join(['crashbackups stop', 'gds read in.gds', f'load {top}', 'select top cell', 'drc euclidean on', 'drc style drc(full)',
    'drc check', 'drc catchup', 'set f [open drc-count.txt w]', 'puts $f [drc list count total]', 'close $f', 'extract all', 'ext2spice lvs',
    'ext2spice -o rb.lvs.spice', 'ext2spice lvs', 'ext2spice cthresh 0', 'ext2spice -o rb.ext.spice', f'flatten {blk}', f'load {blk}', 'save', 'quit -noprompt']) + '\n')
(H / 'rb.sh').write_text('export PDK_ROOT=/foss/pdks PDK=gf180mcuD\n/foss/tools/bin/magic -dnull -noconsole -rcfile /foss/pdks/gf180mcuD/libs.tech/magic/gf180mcuD.magicrc rb.tcl > rb.log 2>&1\n')
subprocess.run(['docker', 'run', '--rm', *f.DOCKER_LIMITS, '--user', f'{os.getuid()}:{os.getgid()}', '-e', 'HOME=/tmp', '--entrypoint', '/bin/bash',
                '--mount', f'type=bind,src={H},dst=/work', '-w', '/work', f.ANALOG_IMAGE, '/work/rb.sh'], capture_output=True, text=True, timeout=3600)
drc = (H / 'drc-count.txt').read_text().strip() if (H / 'drc-count.txt').exists() else 'missing'
lv = f.lvs(H, 'rb.lvs.spice', top, H / 'lvs_reference.spice', top)
rec['readback'] = dict(magic_drc=drc, lvs_unique=lv['unique_match'], lvs_property_errors=lv['property_errors'], lvs_final=lv['final_result'],
                       verdict='pass' if (drc == '0' and lv['unique_match'] and not lv['property_errors']) else 'FAIL')
nd = H / 'neg'; nd.mkdir(); shutil.copy(H / 'rb.lvs.spice', nd / 'lay.spice')
good = (H / 'lvs_reference.spice').read_text(); assert good.count(old) == 1, (old, good.count(old))
(nd / 'bad.spice').write_text(good.replace(old, new))
lv3 = f.lvs(nd, 'lay.spice', top, nd / 'bad.spice', top)
rec['lvs_negative_control'] = dict(change=f'{old!r} -> {new!r}', unique_match=lv3['unique_match'], property_errors=lv3['property_errors'],
                                   final=lv3['final_result'], detected=not lv3['unique_match'])
shutil.copy(H / f'{blk}.mag', G / f'{blk}.mag'); shutil.copy(H / 'rb.ext.spice', G / f'{blk}.ext.spice')
shutil.copy(H / 'lvs.txt', H / f'{blk}-lvs-readback.txt')
rec['ext_sha256'] = sha(G / f'{blk}.ext.spice'); rec['mag_sha256'] = sha(G / f'{blk}.mag')
(H / 'publish.json').write_text(json.dumps(rec, indent=1, default=str) + '\n'); (H / 'in.gds').unlink()
print(json.dumps(rec, default=str)[:3000])
