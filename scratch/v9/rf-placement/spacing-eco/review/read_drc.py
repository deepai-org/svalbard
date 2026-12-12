"""Recount KLayout items and verify the selected GDS and deck metadata."""
from collections import Counter
from pathlib import Path
import argparse
import gzip
import hashlib
import json
import xml.etree.ElementTree as ET

DECKS = {'density':'density', 'main':'all,-antenna,-density,-cup', 'antenna':'antenna'}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check(folder, gds, deck, expected):
    meta = dict(field.split('=',1) for field in (folder/'meta.txt').read_text().split())
    if (meta['exit'], meta['deck'], meta['decks'], meta['sha256']) != ('0','live', DECKS[deck],gds):
        raise ValueError(f'{folder}: incorrect run or GDS')
    report = folder/'report.lyrdb.gz'
    with gzip.open(report) as stream:
        db = ET.parse(stream).getroot()
    if db.tag != 'report-database' or db.findtext('top-cell') != 'pt_chip_top' or db.find('items') is None:
        raise ValueError('Invalid report or top cell')
    names = {c.text for c in db.findall('./categories/category/name')}
    if not names:
        raise ValueError('No categories')
    counts = Counter()
    for row in db.findall('./items/item'):
        category = row.findtext('category').strip("'")
        if category not in names or int(row.findtext('multiplicity')) != 1:
            raise ValueError(f'Unknown or aggregated finding {category}')
        counts[category] += 1
    result = dict(total=sum(counts.values()),rules=dict(counts))
    if result != json.loads((folder/'counts.json').read_text()) or result['total'] != expected:
        raise ValueError(f'{folder}: unexpected findings {result}')
    return dict(**result, gds=gds, report=digest(report), deck=deck)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('gds', type=Path)
    parser.add_argument('deck', choices=DECKS)
    parser.add_argument('--expect',type=int, default=0)
    a=parser.parse_args()
    print(json.dumps(check(a.folder,digest(a.gds),a.deck,a.expect),indent=2))
