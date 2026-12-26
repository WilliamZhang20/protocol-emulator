"""Count configured GRID15 compute sites, excluding routing and off-grid services."""
import argparse
from collections import Counter
from pathlib import Path
from statistics import mean, median

SITES = {'logic': (0, 1, 2), 'timer': (3, 4, 5, 8, 11, 12, 14),
         'shifter': (6, 7, 9, 10, 13)}
# Exclude the low connection blocks, the main CRC parameter alias at
# S6 bits 240..367 and the word/packet selectors. A switch can be busy
# while its associated PE is entirely unused.
FIELDS = {'logic': ((48, 144), (192, 40), (312, 200)),
          'timer': ((192, 15), (368, 64)),
          'shifter': ((192, 30), (368, 144))}


def counts(path):
    words = [int(w, 16) for w in path.read_text().split()]
    if len(words) != 277:
        raise ValueError(f'{path} is not a GRID15 image')
    v = sum(word << (32*i) for i, word in enumerate(words))
    return tuple(sum(any((v >> (512*c+bit)) & ((1 << width)-1)
                         for bit, width in FIELDS[kind]) for c in sites)
                 for kind, sites in SITES.items())


def report(directory):
    rows = [(p.name, counts(p)) for p in sorted(directory.glob('*.hex'))]
    if not rows:
        raise ValueError('no mapped images')
    for label, data in [('all', rows),
                        ('combos', [r for r in rows if 'combo_' in r[0]]),
                        ('other', [r for r in rows if 'combo_' not in r[0]])]:
        if not data:
            continue
        totals = [sum(row) for _, row in data]
        print(label, len(data), 'mean', round(mean(totals), 3), 'median', median(totals),
              'histogram', sorted(Counter(totals).items()))
        for (kind, sites), values in zip(SITES.items(), zip(*(r for _, r in data))):
            print(kind, round(mean(values), 3), 'full', values.count(len(sites)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', type=Path)
    report(parser.parse_args().images)
