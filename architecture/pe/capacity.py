"""Compare local stores without changing the production four-row ISA.

Measure read selection and branch addressing, plus the inactive-bank loader.
Count storage separately using the same latch as the production instructions.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

from peak import Peak, family, family_closure
from architecture.interconnect.fabric import TILES
from architecture.peak_lower import lower
from architecture.peak_mux import select
from architecture.verification.prove import lowered


def fetch(depth, width):
    @family_closure
    def reader(family):
        Bit = family.Bit
        Store = family.BitVector[depth*width]
        PC = family.BitVector[depth.bit_length()-1]
        Output = family.BitVector[23]

        class Fetch(Peak):
            def __call__(self, store: Store, pc: PC, predicate: Bit) -> Output:
                row = [select([store[j*width+i] for j in range(depth)], pc)
                       for i in range(width)]
                target = [predicate.ite(row[i+2], row[i]) for i in (4,5)]
                # Bits 20 and 21 extend false and true addresses for eight rows.
                high = predicate.ite(row[21], row[20]) if width == 22 else (
                    pc[2] if depth == 8 else Bit(0))
                return Output(row[:20] + target + [high])
        return Fetch
    return reader


@family_closure
def refill(family):
    """Accept ten ordered bytes into the inactive bank, committing only at a fence."""
    Bit, Count, Result = family.Bit, family.BitVector[4], family.BitVector[8]

    class Refill(Peak):
        def __call__(self, active: Bit, count: Count, valid: Bit, offset: Count,
                     fence: Bit, abort: Bit) -> Result:
            accept = valid & (offset == count) & (~count[3] | (count[1:3] == 0)) & ~abort
            swap = fence & (count == 10) & ~abort
            inc = accept.ite(count+Count(1), count)
            progress = (abort | swap).ite(Count(0), inc)
            return Result(list(progress) + [active ^ swap, accept & active,
                                            accept & ~active, swap])
    return Refill


def check(model, name, yosys, wd, liberty):
    path = wd/name
    lower(model, name, path, scalar=True)
    rtl = path.with_suffix('.v')
    lowered(family.SMTFamily(), model, name, yosys, rtl, per_bit=True)
    if not liberty:
        return
    script = (f'read_verilog -sv "{rtl}"; synth -top {name} -noabc; '
              f'abc -liberty "{liberty}"; stat -liberty "{liberty}"')
    log = subprocess.check_output([yosys, '-p', script], text=True)
    return float(re.search(r'Chip area for module .*?:\s*([\d.]+)', log)[1])


def run(yosys, liberty, wd):
    f = family.PyFamily()
    bv = f.BitVector
    stage = refill(f)()
    for active in range(2):
        for count in range(11):
            for flags in range(8):
                for offset in range(16):
                    valid, fence, abort = [bool(flags & i) for i in (1,2,4)]
                    got = int(stage(f.Bit(active),bv[4](count),f.Bit(valid),bv[4](offset),
                                    f.Bit(fence),f.Bit(abort)))
                    take = valid and offset == count and count < 10 and not abort
                    flip = count == 10 and fence and not abort
                    assert got & 15 == (0 if flip or abort else count+take)
                    assert got >> 4 & 1 == active ^ flip
                    assert got >> 5 & 3 == ((2-active) if take else 0)
                    assert got >> 7 == flip
    loader = check(refill, 'refill', yosys, wd, liberty)
    if liberty:
        cell = liberty.read_text().split('cell (sg13cmos5l_dlhrq_1)',1)[1]
        latch = float(re.search(r'area\s*:\s*([\d.]+)',cell)[1])
    sites = len(TILES)-TILES.count('L')
    for name, depth, width in [('four',4,20), ('eight',8,22), ('banked',8,20)]:
        model = fetch(depth,width)
        step = model(f)()
        for pc in range(depth):
            for word in range(1 << 6):
                # Exercise every pair of branch targets, with unrelated rows set.
                row = ((word & 15)<<4) | (word>>4 << 20 if width==22 else 0)
                mask = (1 << width)-1
                store = (1 << (depth*width))-1 ^ ((mask ^ row) << (pc*width))
                for pred in range(2):
                    target = row >> (4+2*pred) & 3
                    target |= ((row >> (20+pred) & 1)<<2) if width==22 else pc & 4
                    got = step(bv[depth*width](store),bv[depth.bit_length()-1](pc),f.Bit(pred))
                    assert int(got) == (row & 0xfffff) | (target << 20)
        area = check(model, name, yosys, wd, liberty)
        bits = depth*(width*sites-TILES.count('S'))
        if liberty:
            total = bits*latch + sites*(area + (loader if name=='banked' else 0))
            print(f'{name}: {bits} instruction bits, read/branch {area:.1f} um2 per PE, '
                  f'array estimate {total:.1f} um2')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--yosys', default='yosys')
    parser.add_argument('--liberty', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        run(args.yosys, args.liberty, Path(tmp))
