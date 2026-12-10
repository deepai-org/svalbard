"""Read a completed nominal ngspice run against its archived deck and extraction."""
import argparse
import hashlib
import json
import re
from pathlib import Path

CODES = [-512, -384, -256, -128, -1, 0, 1, 127, 255, 383, 511]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(axis, directory):
    name = 'pt_dac_' + axis
    record = json.loads(Path(__file__).with_name(axis + '-extraction.json').read_text())
    netlist = directory / (name + '.rc.spice')
    if digest(netlist) != record[name + '.rc.spice_sha256'] or digest(directory/'tt.sp') != record['tt.sp_sha256']:
        raise ValueError('bench or netlist differs from archived extraction')
    log = (directory/'tt.log').read_text()
    if 'ngspice-' not in log.lower() or 'done' not in log.lower() or 'simulation(s) aborted' in log.lower():
        raise ValueError('nominal simulation incomplete')
    meas = {key:float(value) for key,value in re.findall(
        r'^(vcm\d+|vn\d+)\s*=\s*([-+.\deE]+)\s*$', log, re.MULTILINE)}
    volts = [meas[f'vcm{i}']-meas[f'vn{i}'] for i in range(len(CODES))]
    return dict(block='dac_'+axis, codes=CODES, meas=meas, rc=0, corner=['typical',27.0,3.3],
                monotonic_at_sampled_codes=all(y>x for x,y in zip(volts,volts[1:])),
                gds_sha256=record['gds_sha256'],netlist_sha256='sha256:'+digest(netlist),
                bench_sha256='sha256:'+digest(directory/'tt.sp'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('axis', choices=['i','q'])
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    print(json.dumps(read(args.axis,args.directory),indent=2))
