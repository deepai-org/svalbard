#!/bin/sh
# klxref.sh <kllvs workdir> : list the mismatched circuits / devices / nets of a KLayout read-back LVS run (kllvs.sh)
cat > $1/rd.py <<'P'
import klayout.db as db
l = db.LayoutVsSchematic(); l.read('/w/run/in.lvsdb'); xr = l.xref()
for c in xr.each_circuit_pair():
    print('circuit', c.first().name if c.first() else None, '|', c.second().name if c.second() else None, c.status())
    n = 0
    for d in xr.each_device_pair(c):
        if d.status() != db.NetlistCrossReference.Match:
            a, b = d.first(), d.second()
            print('  dev', a.expanded_name() if a else None, a.device_class().name if a else '', '|', b.expanded_name() if b else None, b.device_class().name if b else ''); n += 1
            if n > 25: break
    m = 0
    for p in xr.each_net_pair(c):
        if p.status() != db.NetlistCrossReference.Match:
            print('  net', p.first().name if p.first() else None, '|', p.second().name if p.second() else None); m += 1
            if m > 15: break
P
docker run --rm --network none -v $1:/w --entrypoint /bin/bash sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305 -c 'export LD_LIBRARY_PATH=/foss/tools/klayout PYTHONPATH=/foss/tools/klayout/pymod; python3 /w/rd.py'
