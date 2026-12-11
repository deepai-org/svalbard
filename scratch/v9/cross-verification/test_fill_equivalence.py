"""Exercise record-order tolerance and geometry, multiplicity, hierarchy and unit controls."""
import struct
import tempfile
from pathlib import Path
from fill_equivalence import scan


def record(tag, payload=b''):
    return struct.pack('>HH', 4+len(payload), tag) + payload


def rectangle(x):
    coords = struct.pack('>10i', x,0,x,10,x+10,10,x+10,0,x,0)
    return (record(0x0800) + record(0x0d02, b'\0\x22') + record(0x0e02, b'\0\0')
            + record(0x1003, coords) + record(0x1100))


def stream(elements, stamp=0, units=1, name=b'METAL1_FILL\0'):
    dates = struct.pack('>12H', *([stamp]*12))
    return (record(0x0002, b'\0\x03') + record(0x0102, dates) + record(0x0206,b'RF')
            + record(0x0305, bytes([units])*16) + record(0x0502, dates)
            + record(0x0606, name) + b''.join(elements) + record(0x0700) + record(0x0400))


with tempfile.TemporaryDirectory() as d:
    p = Path(d)/'case.gds'

    def measure(data):
        p.write_bytes(data)
        return scan(p)['canonical_sha256']

    a,b = rectangle(0), rectangle(20)
    ref = measure(stream([a,b]))
    assert measure(stream([b,a], stamp=1)) == ref
    for data in (stream([a,rectangle(21)]), stream([a]), stream([a,b,b]),
                 stream([a,b], units=2), stream([a,b], name=b'METAL2_FILL\0')):
        assert measure(data) != ref
    assert measure(stream([a,b], name=b'CORE')) != measure(stream([b,a], name=b'CORE'))
    try:
        measure(stream([a,b])[:-4])
    except ValueError:
        pass
    else:
        raise AssertionError('accepted incomplete library')
print('Fill comparison controls passed')
