"""Audit actual DMA endpoint selectors alongside stream metadata."""
from collections import Counter
import json
from pathlib import Path
import sys


def census(result, images):
    rows = list(json.loads(result.read_text()).values())
    ports = Counter()
    for image in images.glob('*.hex'):
        index = int(image.name.split('-')[0])
        row = rows[index]
        assert row['status'] == 'ok'
        words = [int(x, 16) for x in image.read_text().splitlines()]
        assert words[82] & 0x1f00 == 0, 'experimental source mask collides with a program'
        wc = sum(word << (32 * k) for k, word in enumerate(words[240:244]))
        for name, shift in [('host', 109), ('held', 113)]:
            count = row['ports'].count(name)
            primary = (wc >> shift) & 15
            secondary = (wc >> (shift + 8)) & 15
            if count:
                assert wc >> 125 & 1 and 15 not in (primary, secondary) and primary != secondary
            ports[name, count] += 1
    assert sum(n for (k, _), n in ports.items() if k == 'host') == sum(
        row['status'] == 'ok' for row in rows)
    print(ports)


if __name__ == '__main__':
    census(*map(Path, sys.argv[1:]))
