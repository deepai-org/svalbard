"""Run timing/lo_rows.py-style layout builds with the analog image (pinned canary absent): Magic 8.3.678 / netgen."""
import sys, subprocess, types, json
T = '/home/ubuntu/svalbard-lomdd/projects/programmable_transceiver_platform/analog/timing'
sys.path.insert(0, T)
import layout_engine as le
AN = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
le.PDK = '/foss/pdks/gf180mcuD'
_run = subprocess.run
def run(cmd, *a, **k):
    if isinstance(cmd, list) and cmd[:2] == ['docker', 'run'] and le.DIGITAL_IMAGE in cmd:
        i = cmd.index(le.DIGITAL_IMAGE); ep = cmd.index('--entrypoint')
        tool = cmd[ep + 1]
        rest = cmd[i + 1:]
        if tool == '/bin/sh':
            rest = ['-c', 'export PATH=/foss/tools/bin:$PATH; ' + rest[1]]
        else:   # netgen with args
            rest = ['-c', 'export PATH=/foss/tools/bin:$PATH; ' + tool + ' ' + ' '.join("'" + x + "'" for x in rest)]
        cmd = cmd[:ep] + ['--entrypoint', '/bin/sh'] + cmd[ep + 2:i] + [AN] + rest
        cmd = [c.replace('/pdk/gf180mcuD', '/foss/pdks/gf180mcuD') for c in cmd]
    return _run(cmd, *a, **k)
le.subprocess = types.SimpleNamespace(run=run, PIPE=subprocess.PIPE)
import lo_rows, timing_flow as tf
blk = sys.argv[1]; name = sys.argv[2] if len(sys.argv) > 2 else lo_rows.PUBLISHED.get(blk, 'r4')
lay = tf.build_layout(blk, publish='clean' if '--publish' in sys.argv else 'never', **lo_rows.plan(blk, name))
print(json.dumps(dict(block=blk, plan=name, size_um=lay['layout']['size_um'], area_um2=lay['layout']['area_um2'],
                      drc=lay['drc_errors'], lvs_unique=lay['lvs'].get('unique_match'), klayout=lay['klayout'],
                      clean=lay['layout_clean'], published=lay['published'], stage=lay['stage']), default=str))
