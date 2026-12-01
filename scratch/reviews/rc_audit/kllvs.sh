#!/bin/sh
# kllvs.sh <gds> <lvs_reference.spice> <top> <workdir> : KLayout GF180 LVS (analog image) of the GDS read back from disk
set -e; W=$4; rm -rf $W; mkdir -p $W; chmod 777 $W; cp $1 $W/in.gds
python3 $(dirname $0)/cdl.py $2 $W/ref.cdl
# Read-back only (not the tapeout GDS): Magic writes MIM caps with FUSETOP 75/0 + CAP_MK 117/5 but no MIM_L_MK 117/10,
# which the KLayout deck needs to extract cap_mim_*; add it over every FUSETOP that sits in a CAP_MK
cat > $W/mimmk.py <<'P'
import klayout.db as db
ly = db.Layout(); ly.read('/w/in.gds'); t = ly.top_cell()
ft, mk = ly.layer(75, 0), ly.layer(117, 5); lm = ly.layer(117, 10)
f = db.Region(t.begin_shapes_rec(ft)).interacting(db.Region(t.begin_shapes_rec(mk))) - db.Region(t.begin_shapes_rec(lm))
t.shapes(lm).insert(f); ly.write('/w/in.gds'); print('MIM_L_MK added on', f.count(), 'MIM')
P
docker run --rm --network none -v $W:/w --entrypoint /bin/bash sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305 -c "export LD_LIBRARY_PATH=/foss/tools/klayout PYTHONPATH=/foss/tools/klayout/pymod; python3 /w/mimmk.py" 
docker run --rm --network none --cpus 3 -v $W:/w --entrypoint /bin/bash sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305 -c "export PATH=\$PATH:/foss/tools/bin:/foss/tools/klayout LD_LIBRARY_PATH=/foss/tools/klayout PDK_ROOT=/foss/pdks PDK=gf180mcuD; python3 /foss/pdks/gf180mcuD/libs.tech/klayout/tech/lvs/run_lvs.py --layout=/w/in.gds --netlist=/w/ref.cdl --variant=D --topcell=$3 --run_dir=/w/run --run_mode=${KL_MODE:-flat} --top_lvl_pins > /w/kl.log 2>&1" || true
grep -E "Netlists (don't )?match|Congratulations" $W/kl.log | tail -1
