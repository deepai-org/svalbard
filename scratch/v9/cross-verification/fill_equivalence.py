"""Compare GDS records, ignoring timestamps and element order only within fill cells."""
import argparse
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct


def require(ok, context):
    if not ok:
        raise ValueError(context)


def scan(path):
    ordered = hashlib.sha256()
    counts = {}
    offset = start = 0
    name = None
    libraries = 0
    with path.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
        raw = hashlib.sha256(data).hexdigest()
        while offset < len(data):
            size, tag = struct.unpack_from('>HH', data, offset)
            end = offset + size
            require(size >= 4 and not size % 2 and end <= len(data), offset)
            if tag in (0x0102, 0x0502):
                require(size == 28 and name is None, offset)
                libraries += tag == 0x0102
                ordered.update(memoryview(data)[start:offset+4])
                start = end
            elif tag == 0x0606:
                require(name is None, offset)
                name = data[offset+4:end].rstrip(b'\0').decode('ascii')
                require(name not in counts, name)
                if re.fullmatch(r'(?:METAL[1-5]|COMP|POLY2)_FILL', name):
                    ordered.update(memoryview(data)[start:end])
                    start = end
                    elements = []
                else:
                    elements = None
            elif tag == 0x1100 and name is not None and elements is not None:
                elements.append(hashlib.sha256(memoryview(data)[start:end]).digest())
                start = end
            elif tag == 0x0700:
                require(name is not None, offset)
                if elements is not None:
                    require(start == offset, name)
                    ordered.update(struct.pack('>Q', len(elements)))
                    elements.sort()
                    for digest in elements:
                        ordered.update(digest)
                counts[name] = None if elements is None else len(elements)
                name = None
                elements = None
            offset = end
        require(tag == 0x0400 and libraries == 1 and name is None and counts, 'incomplete library')
        ordered.update(memoryview(data)[start:])
    return dict(sha256=raw, canonical_sha256=ordered.hexdigest(), cells=len(counts),
                fill_elements={k: v for k, v in counts.items() if v is not None})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('preview', type=Path)
    parser.add_argument('release', type=Path)
    args = parser.parse_args()
    a, b = scan(args.preview), scan(args.release)
    same = all(a[k] == b[k] for k in ('canonical_sha256', 'cells', 'fill_elements'))
    print(json.dumps(dict(preview=a, release=b, equivalent=same), indent=2))
    require(same, 'different GDS content')
