#!/bin/bash
# K3 stage 1 (chip-killer check, v3-plan.md): extract every pad master placed in a chip GDS, from THAT GDS (not from the
# family's published pad GDS), with the PDK KLayout LVS deck (extraction only, no comparison is judged).
#   k3_padext.sh <chip.gds> <outdir> [cell,cell,..]     -> <outdir>/<cell>.cir (+ .log), one docker job, 1 cpu
# Default cells: every top-level / provider-ring pad master: gf180mcu_fd_io__* (no fill/cor), selected_host_output*,
# pad_* , atb_pad. NEG_OXIDE=1: an extra cell neg_oxide__<first bi_24t> is written with a 03v3 nfet whose drain is drawn
# on the PAD metal (seeded defect: k3_padring.py must flag it).
set -eu
G=$(readlink -f "$1"); O=$(mkdir -p "$2" && cd "$2" && pwd); CELLS=${3:-}
H=$(cd "$(dirname "$0")" && pwd)
IMG=${KL_IMAGE:-sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305}
docker run --rm --name "k3ext-$$" --network none --cpus 1 --memory 16g --user "$(id -u):$(id -g)" -e HOME=/tmp -e OMP_NUM_THREADS=1 \
  -e CELLS="$CELLS" -e NEG_OXIDE="${NEG_OXIDE:-0}" -v "$(dirname "$G")":/g:ro -v "$O":/o -v "$H":/k:ro --entrypoint /bin/bash "$IMG" -c '
export PATH=$PATH:/foss/tools/klayout LD_LIBRARY_PATH=/foss/tools/klayout
cd /o; klayout -b -zz -r /k/k3_padsplit.py -rd gds=/g/'"$(basename "$G")"' -rd cells="$CELLS" -rd neg="$NEG_OXIDE" || exit 2
cp -r /foss/pdks/gf180mcuD/libs.tech/klayout/tech/lvs /tmp/deck
for g in /o/split/*.gds; do c=$(basename $g .gds)
  printf ".subckt %s\n.ends\n" "$c" > /tmp/dummy.spice
  klayout -b -r /tmp/deck/gf180mcu.lvs -rd thr=1 -rd run_mode=deep -rd metal_top=11K -rd mim_option=B -rd metal_level=5LM \
    -rd poly_res=1k -rd mim_cap=2 -rd lvs_sub=gf180mcu_gnd -rd verbose=false -rd spice_net_names=true -rd spice_comments=false \
    -rd scale=false -rd schematic_simplify=false -rd net_only=false -rd top_lvl_pins=true -rd combine=false -rd purge=false \
    -rd purge_nets=false -rd implicit_connect=true -rd topcell="$c" -rd input=$g -rd schematic=/tmp/dummy.spice \
    -rd report=/tmp/x.lvsdb -rd target_netlist=/o/$c.cir > /o/$c.log 2>&1
  echo "$c $(grep -c "^M" /o/$c.cir 2>/dev/null) MOS"
done; rm -rf /o/split'
