set -euo pipefail
cd "$(dirname "$0")"
trap 'echo $? > extract.exit' EXIT
root=/home/ubuntu/svalbard-coord
n=$root/scratch/wired_tx/s16/net
g=$root/projects/programmable_transceiver_platform/analog/wired_tx/generated/fast/pt_wiredtx8.gds
test "$(sha256sum "$g"|cut -d' ' -f1)" = d5005e37eccebf9c1dd63b927ab1154f8076f0bcf962d71149aeb71c5a361482
sha256sum "$g" "$n"/{extfull16,fixcap16,check16}.py > inputs.sha256
cp "$g" net/pt_wiredtx8.gds
sed 's/tools.ANALOG_IMAGE/"sha256:490e0fc74972de2e995f1fd70e4ae3ed7f4a7457e1d922a999e270d7ec0460d7"/' "$n/extfull16.py" > net/extfull16.py
python3 net/extfull16.py pt_wiredtx8
test -s xk/pt_wiredtx8/full.rc.spice
mkdir -p xk/conly
cp "$g" xk/conly/in.gds
sed -e '/^extract do resistance/d' -e '/^ext2sim labels on/,/^extresist all/d' -e 's/extresist on/extresist off/' -e 's/full.rc.spice/conly.spice/' xk/pt_wiredtx8/rc.tcl > xk/conly/rc.tcl
docker run --rm --network none --cpus 1 --memory 6g --entrypoint /bin/bash -v "$PWD/xk/conly:/work" -w /work svalbard/librelane-gf180-guarded:2026.11 -lc 'magic -dnull -noconsole -rcfile /foss/pdks/gf180mcuD/libs.tech/magic/gf180mcuD.magicrc /work/rc.tcl > rc.log 2>&1'
python3 "$n/fixcap16.py" xk/conly/conly.spice xk/pt_wiredtx8/full.rc.spice fixed.spice
sha256sum --quiet -c inputs.sha256
sha256sum fixed.spice
