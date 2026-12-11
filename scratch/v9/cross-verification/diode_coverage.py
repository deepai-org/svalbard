"""Check INT-37 on a full candidate stream, excluding foundry IO as in diode_lvpwell_fix."""
import hashlib
import json
import sys

import klayout.db as db


def check(path):
    with open(path, 'rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    layout = db.Layout()
    layout.read(path)
    top = layout.top_cell()

    def layer(number, datatype=0):
        index = layout.find_layer(number, datatype)
        if index is None:
            raise ValueError((number, datatype))
        shapes = top.begin_shapes_rec(index)
        for name in ('*CDNS*', 'gf180mcu_fd_io__*'):
            shapes.unselect_cells(name)
        return db.Region(shapes)

    marked = layer(115, 5)
    active = (layer(22) & marked) & layer(32)
    diodes = (active - layer(21) - layer(12)).merged()
    wells = layer(204)
    if diodes.is_empty():
        raise ValueError('no qualifying diode found')
    seed = db.Region(next(diodes.each()))
    missing = (diodes - wells).merged()
    control = (diodes - (wells - seed)).merged()
    result = dict(sha256=digest, top=top.name, dbu_um=layout.dbu,
                  diodes=diodes.count(), uncovered=missing.count(),
                  uncovered_area_dbu2=missing.area(), removed_well_box=str(seed.bbox()),
                  control_uncovered=control.count(), control_exact=(control ^ seed).is_empty())
    print(json.dumps(result, indent=2))
    return missing.is_empty() and result['control_exact'] and control.count() == 1


if __name__ == '__main__':
    sys.exit(0 if check(sys.argv[1]) else 1)
