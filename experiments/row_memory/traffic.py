"""Measure successful DMA handshakes, SRAM grants and blocked PE outputs."""
from collections import Counter, defaultdict
from pathlib import Path
import sys
from xml.etree import ElementTree


def process(path):
    grants = Counter()
    streams = defaultdict(list)
    rows = defaultdict(list)
    stalls = defaultdict(list)
    for line in path.read_text().splitlines():
        t, *values = line.split()
        t = int(t)
        read, write, page, blocked, bindings, west, east = map(lambda v:int(v,16),values)
        assert west in (0,1,2,4) and east in (0,1,2,4)
        grants['both banks'] += bool(west and east)
        grants['both DMA'] += bool(west>1 and east>1)
        grants['host and DMA'] += (west==1 and east>1) or (east==1 and west>1)
        dma = {(bindings>>s & 15)-1 for s in (8,24,28)}
        for p in range(12):
            if blocked>>p & 1:
                if p in dma:
                    stalls[p].append(t)
                else:
                    grants["host blocked"] += 1
        for shift,mask,direction in [(0,read&1,'r'),(16,read&2,'r'),(8,write&1,'w'),
                                     (24,(write&2) or (page&1),'w'),(28,page&2,'w')]:
            if mask:
                p = (bindings>>shift & 15)-1
                assert p in range(12)
                rows[p//4].append((t,direction))
                streams[p,direction].append(t)
                grants[direction] += 1
    peaks = Counter()
    for row in rows.values():
        times = [t for t,_ in row]
        grants['same row opposite'] += len({t for t,d in row if d=='r'} & {t for t,d in row if d=='w'})
        for width in (1,2,4,8,16,32,64):
            first = 0
            for i,t in enumerate(times):
                while times[first] <= t-width:
                    first += 1
                peaks[width] = max(peaks[width],i-first+1)
    grants['blocked'] = sum(map(len,stalls.values()))
    for seq in stalls.values():
        run = 0
        for i,t in enumerate(seq):
            run = run+1 if i and t==seq[i-1]+1 else 1
            peaks['blocked'] = max(peaks['blocked'],run)
    for (_,d),seq in streams.items():
        for a,b in zip(seq,seq[1:]):
            peaks[d] = max(peaks.get(d,-10**10), a-b)
    return grants, peaks


def summary(paths):
    total = Counter()
    maxima = {}
    cases = Counter()
    for path in paths:
        xml = ElementTree.parse(path.with_suffix('.xml'))
        test, = xml.findall(".//testcase[@name='chip_compiled_programs']")
        assert test.find('failure') is None and test.find('skipped') is None
        counts, peaks = process(path)
        total.update(counts)
        cases.update(k for k,v in counts.items() if v)
        for k,v in peaks.items():
            maxima[k] = max(maxima.get(k,(-10**10,'')),(v,path.name))
    print(len(paths),total,cases)
    for key in ('r','w'):
        if key in maxima:
            gap, name = maxima.pop(key)
            print('Minimum spacing',key,-gap,name)
    print('Window peaks and longest DMA stall',maxima)


if __name__ == '__main__':
    summary([f for d in sys.argv[1:] for f in sorted(Path(d).glob('*.flow'))])
