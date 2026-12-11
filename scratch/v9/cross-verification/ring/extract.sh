set -euo pipefail
cd "$(dirname "$0")"
base=/home/ubuntu/svalbard-coord/scratch/v9/tim13
for v in old new;do
 g=$base/pll_ring.gds
 if [[ $v == new ]];then g=$base/pll_ring.v9.gds;fi
 mkdir -p "$v"
 cp "$g" "$v/ring.gds"
 cat > "$v/extract.tcl" <<'EOF'
crashbackups stop
drc off
gds read ring.gds
load pt_pll_ring
select top cell
extract all
ext2spice lvs
ext2spice hierarchy off
ext2spice cthresh 0
ext2spice subcircuit top on
ext2spice -o ring.spice
quit -noprompt
EOF
 docker run --rm --network none --cpus 1 --memory 3g --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD/$v:/work" -w /work --entrypoint /bin/bash svalbard/librelane-gf180-guarded:2026.11 -lc 'magic -dnull -noconsole -rcfile /foss/pdks/gf180mcuD/libs.tech/magic/gf180mcuD.magicrc /work/extract.tcl > magic.log 2>&1' > "$v/docker.log" 2>&1
 test -s "$v/ring.spice"
done
