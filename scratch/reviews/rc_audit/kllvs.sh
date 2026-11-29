#!/bin/sh
# kllvs.sh <gds> <lvs_reference.spice> <top> <workdir> : KLayout GF180 LVS (analog image) of the GDS read back from disk
set -e; W=$4; rm -rf $W; mkdir -p $W; chmod 777 $W; cp $1 $W/in.gds
python3 $(dirname $0)/cdl.py $2 $W/ref.cdl
docker run --rm --network none --cpus 3 -v $W:/w --entrypoint /bin/bash sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305 -c "export PATH=\$PATH:/foss/tools/bin:/foss/tools/klayout LD_LIBRARY_PATH=/foss/tools/klayout PDK_ROOT=/foss/pdks PDK=gf180mcuD; python3 /foss/pdks/gf180mcuD/libs.tech/klayout/tech/lvs/run_lvs.py --layout=/w/in.gds --netlist=/w/ref.cdl --variant=D --topcell=$3 --run_dir=/w/run --run_mode=flat --top_lvl_pins > /w/kl.log 2>&1" || true
grep -E "Netlists (don't )?match|Congratulations" $W/kl.log | tail -1
