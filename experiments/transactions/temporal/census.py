"""Count-only bounds for candidate grids. No claim of placement or timing."""
from collections import Counter
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'sequencer'))
from fusion import counts, pairs, read, SITES


def analyze(images, chip):
    distribution = Counter()
    misses = []
    for path in sorted(images.glob('*.hex')):
        v = read(path)
        logic, timers, serial = counts(path)
        timers -= len(list(pairs(v)))
        distribution[logic,timers,serial] += 1
        # Each F can occupy one role at a time.
        if logic > 4 or max(0,timers-3)+max(0,serial-3)>2:
            modes = []
            for c in SITES['timer']:
                w = v >> (512*c+368)
                if w & ((1<<64)-1):
                    modes.append((c, w&65535, (w>>32)&7))
            misses.append((path.name,logic,timers,serial,modes))
    if not distribution:
        raise ValueError('empty corpus')
    for t,s,f in ((3,3,2),(2,2,4)):
        good = sum(n for (l,a,b),n in distribution.items()
                   if l<=4 and max(0,a-t)+max(0,b-s)<=f)
        demand = Counter()
        for (_,a,b),n in distribution.items():
            demand[max(0,a-t)+max(0,b-s)] += n
        print((t,s,f),good,'/',sum(distribution.values()), 'F demand', sorted(demand.items()))
    print('A exceptions (L,T,S and site,first,mode)',*misses,sep='\n')
    widths = Counter()
    endpoints = Counter()
    sizes = Counter()
    spans = Counter()
    from locality import assignments, HUB
    for path in chip.glob('compiled*sw/*.hex'):
        buffers = json.loads(path.with_suffix('.mesh.json').read_text()).get('dma_buffers', {})
        for stripe in (512, 1024):
            spans[stripe] += any(b['base']//stripe != (b['base']+b['bytes']-1)//stripe
                                 for b in buffers.values() if b['bytes'])
        sizes[tuple(sorted(b['bytes'] for b in buffers.values()))] += 1
        widths[any(b['bytes']>512 for b in buffers.values())] += 1
    for name in ('compiled_sw','compiled_nibble_sw','compiled','burst_page'):
        for path in (chip/name).glob('*.hex'):
            for c,_,side,_ in assignments(read(path)):
                endpoints[str(path.relative_to(chip)) if (HUB[c]>=9)!=side else 'local'] += 1
    print('buffer sizes', sizes, 'crossing boundaries', spans)
    print('any reservation >512', widths, 'endpoints', endpoints)


if __name__ == '__main__':
    analyze(*map(Path,sys.argv[1:]))
