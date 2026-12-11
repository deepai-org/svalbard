set -euo pipefail
cd "$(dirname "$0")"
trap 'echo $? > audit.exit' EXIT
r=/home/ubuntu/svalbard-coord/scratch/integration/v9-wired-six-a
p=/tmp/v9b-release-integration/projects/programmable_transceiver_platform
img=svalbard/librelane-gf180-guarded:2026.11
sha256sum "$r/route/routed.def" "$p/verification/bootpath/rcx.tcl" "$p/integration/assembly/hookmc_vias.lef" "$r"/lef/*.lef > inputs.sha256
grep -q '^c26a9a5c' inputs.sha256
docker image inspect "$img" --format '{{.Id}}' >image.id
python3 - "$r/route/routed.def" <<'PY'
from pathlib import Path
import sys,re
raw=Path(sys.argv[1]).read_text()
assert raw.count('NONDEFAULTRULE SIGW')==6
sig=raw.split('    - SIGW\n')[1].split(';')[0]
for kind,scale in [('native',None),('narrow',[230,280,280,280,440]),('intermediate',[560,560,840,840,900])]:
    s=sig
    if scale:
        for i,w in enumerate(scale,1):
            s,n=re.subn(f'(?<=LAYER Metal{i} WIDTH )'+r'\d+',str(w),s)
            assert n==1
    Path(kind).mkdir()
    Path(kind,'probe.def').write_text(raw.replace(sig,s))
PY
