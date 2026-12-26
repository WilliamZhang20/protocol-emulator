"""Measure placed register centroids using named Q nets and switch latches."""
from collections import defaultdict
from math import dist
from pathlib import Path
import re
from statistics import mean
import sys


def measure(path):
    text = path.read_text().replace('\\','')
    scale = int(re.search(r'UNITS DISTANCE MICRONS (\d+)',text)[1])
    positions = {}
    groups = defaultdict(set)
    for name,x,y in re.findall(r' - (\S+) \S+ \+ (?:FIXED|PLACED) \( (\d+) (\d+) \)',text):
        positions[name] = (int(x)/scale,int(y)/scale)
        m = re.match(r'fabric.fabric.switch_\[(\d+)\].*latch',name)
        if m:
            groups['SB'+m[1]].add(name)
    for name,cell in re.findall(r' - fabric\.(?:fabric\.)?(shared_crc|aux_crc|reader2?|writer2?|group_\d+)\.\S+ \( (\S+) Q \)',text):
        if cell in positions:
            groups[name].add(cell)

    centers = {k:tuple(map(mean,zip(*(positions[c] for c in ids)))) for k,ids in groups.items()}
    for k in sorted(centers):
        print(f'{k:12} {len(groups[k]):3} registers at {centers[k][0]:.1f}, {centers[k][1]:.1f} um')
    for crc,sb in [('shared_crc','SB7'),('aux_crc','SB3')]:
        print(f'{crc} to {sb}: {dist(centers[crc],centers[sb]):.1f} um')


if __name__ == '__main__':
    measure(Path(sys.argv[1]))
