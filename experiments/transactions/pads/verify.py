"""Independent structural checks for all images, plus selector RTL proofs."""
import argparse
from collections import Counter
from pathlib import Path
import subprocess
from architecture.fabric import OWNER, KINDS, BASE, active, injection_mask
from study import HERE, ROOT, pack, read, reach, fields, PAIRS
import border


def read_muxes(v, site):
    cell = OWNER[site]
    count = dict(timer=3, logic=8, shifter=6)[KINDS[cell]]
    locations = [(512*cell+192,count)]
    if cell == 6:
        locations.append((512*6+64,1))
    if site == 3:
        locations.append((512*4+32,4))
    if site == 7:
        locations.append((512*3+64,5))
    for addr,n in locations:
        for i in range(n):
            yield v >> (addr+5*i) & 31


def check_border(old, new, lane, code):
    if not code:
        return 0
    if 2<=code<18:
        site = border.sites_for(lane,2)[(code-2)//4]
        return 2+4*OWNER[site]+(code-2)%4
    assert lane not in (2,3) and 18<=code<34
    target = border.sites_for(lane,2)[(code-18)//4]
    source = target+5 if target<5 else target-5
    slot = (6 if target<5 else 10)+(code-18)%4
    owner = OWNER[source]
    bit = 8*BASE[source]+4*active(source).index(slot)
    sel = new >> bit & 15
    assert 1<=sel<=4
    if injection_mask(source) & 3<<(2*slot):
        assert not (new >> (512*owner+2*slot) & 3)
    return 4*owner+1+sel


def verify(v, mode):
    new = pack(v,mode)
    assert new is not None
    if mode in ('local', 'northwest'):
        from check_local import check
        check(v, new, mode == 'northwest')
        return 0
    data = list(fields(v))
    if mode=='pairs':
        assert new==v
        for a,b in PAIRS:
            assert len({data[i][1] for i in (a,b)}-{0,1})<=1
        return 0
    allowed = 0
    selectors = []
    lanes = [0,1]
    for lane in range(6):
        pos = 996*8+80*(lane//2)+52+12*(lane%2)
        allowed |= 4095<<pos
        code = new >> pos & 63
        if mode=='border':
            code = check_border(v,new,lane,code)
        else:
            assert reach(mode)[lane] >> code & 1
        lanes.append(code)
        selectors.append((new >> (pos+6) & 7,new >> (pos+9) & 7))
    for i,(d,e) in enumerate(selectors):
        assert (lanes[d],lanes[e]) == data[i]
    changes = 0
    if mode=='border':
        for site in range(5,10):
            for k,slot in enumerate(active(site)):
                shift = 8*BASE[site]+4*k
                if not ((v^new) >> shift & 15):
                    continue
                assert slot>=6 and v >> shift & 15 == 0
                target=site-5 if slot<10 else site+5
                assert slot+6 not in read_muxes(v,target)
                cell=OWNER[target]
                if KINDS[cell]=='shifter':
                    for j in (32,36):
                        assert v >> (512*cell+j) & 15 != slot+2
                allowed |= 15<<shift
                changes += 1
    assert not (new^v) & ~allowed
    return changes


if not __debug__:
    raise RuntimeError("Verification requires Python assertions")


def audit(directory, modes=('shared','hybrid','border','pairs')):
    rows = list(directory.glob('*.hex'))
    assert rows
    stats = Counter()
    for path in rows:
        image=read(path)
        for mode in modes:
            n=verify(image,mode)
            if n:
                stats['changed_images']+=1
                stats['extra_links']+=n
        events = [set() for _ in range(3)]
        for site in range(15):
            events[site//5].update(x for x in read_muxes(image,site) if 20<=x<32)
        stats['over_four_events_in_row'] += any(len(row)>4 for row in events)
        stats['same_event_in_multiple_rows'] += sum(map(len,events))>len(set.union(*events))
    print(len(rows),dict(stats))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('images',type=Path,nargs='+')
    for directory in p.parse_args().images:
        audit(directory)
