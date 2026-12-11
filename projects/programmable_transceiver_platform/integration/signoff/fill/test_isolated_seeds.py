"""Exercise K10 on synthetic GDS with real metal through the seed centres."""
import tempfile
from pathlib import Path
import sys
import klayout.db as db

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fill_short_check import check


def run():
    ly = db.Layout()
    ly.dbu = 0.001
    top = ly.create_cell('test')
    for layer, x, y, w, h in [(34, 0, 0, 2000, 2000), (37, 10000, 0, 10000, 10000),
                                (42, 14000, 0, 2000, 10000), (36, 34000, 0, 2000, 10000)]:
        top.shapes(ly.layer(layer, 0)).insert(db.Box(x, y, x+w, y+h))
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp)/'seed.gds')
        ly.write(path)
        boxes = [['cell', 'master', 30, 0, 40, 10]]
        for keep in (None, boxes):
            assert check(path, keep, False)['fail'] == 0
            report = check(path, keep, True)
            assert report['fail'] == 2 + bool(keep)
            assert report['touch']['Metal1'] == sum(report['touch'].values()) == 1
            assert report['in_pad_per_layer']['Metal3'] == report['in_pad'] == 1
            assert report.get('in_boxes', 0) == int(bool(keep))
        top.shapes(ly.layer(42, 0)).insert(db.Box(10000, 0, 20000, 10000))
        ly.write(path)
        try:
            check(path, boxes, True)
        except ValueError as error:
            assert 'No isolated fault site on layer 42' in str(error)
        else:
            raise AssertionError('Fully covered pad cannot isolate a pad dummy')
        print('K10 isolated seed tests passed')


if __name__ == '__main__':
    run()
