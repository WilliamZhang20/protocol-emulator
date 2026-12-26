"""Measure timer program depth on real vectors after private clock fusion."""
from collections import Counter
from pathlib import Path
import sys
from overlay import encode, SITES
from fusion import pairs, read, counts
from program import timer, assemble

def pressure(root):
    sites, images, serial = Counter(), Counter(), Counter()
    for path in sorted(root.glob('*.hex')):
        v=read(path)
        encode(v)
        fused={t for _,t,_ in pairs(v)}
        depths=[]
        for c in set(SITES['timer'])-fused:
            args=[v>>(512*c+368+16*i)&65535 for i in range(4)]
            ops=timer(*args)
            if ops:
                depths.append(len(assemble('T',2,['start','edge'],ops)))
        _,t,s=counts(path)
        if len(depths)+len(fused)!=t:
            raise ValueError(path)
        sites.update(depths)
        images[max(depths,default=0)]+=1
        serial.update(fused=len(fused),external=s-len(fused))
    if not images:
        raise ValueError('empty corpus')
    print('timer depths',sites,'image maxima',images,'serial clocks',serial)

if __name__=='__main__':
    pressure(Path(sys.argv[1]))
