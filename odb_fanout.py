"""Remove redundant local branches of OpenROAD fanout trees before CTS."""
import re

import click
from reader import click_odb
import odb


def span(pins):
    points = [pin.getAvgXY() for pin in pins]
    if not all(valid for valid, _, _ in points):
        raise ValueError("Fanout repair needs placed signal pins")
    return sum(max(axis) - min(axis) for axis in zip(*(point[1:] for point in points)))


def editable(net):
    return (net and not net.isDoNotTouch() and not net.getBTerms()
            and not net.getWire() and net.getSigType() == "SIGNAL")


def prune_fanout(block, microns, max_loads):
    """Collapse a buffer only if its driver can cover both branches locally."""
    bound = round(microns * block.getDefUnits())
    removed = saved = 0
    buffers = [i for i in block.getInsts() if re.fullmatch(r"fanout[0-9]+", i.getName())
               and i.getMaster().getName() == "sg13cmos5l_buf_1"]
    for inst in sorted(buffers, key=lambda i: i.getName()):
        if inst.isDoNotTouch() or inst.isFixed():
            continue
        parent = inst.findITerm("A").getNet()
        branch = inst.findITerm("X").getNet()
        if not editable(parent) or not editable(branch) or parent.getName() == branch.getName():
            continue
        src, dst = list(parent.getITerms()), list(branch.getITerms())
        # Two buffer pins and one original driver disappear from the load count.
        if len(src) + len(dst) > max_loads + 3:
            continue
        loads = [p for p in dst if p.getInst().getName() != inst.getName()]
        remain = [p for p in src if p.getInst().getName() != inst.getName()]
        if not loads or any(p.getIoType() != "INPUT" for p in loads):
            continue
        if any(p.getInst().isDoNotTouch() or p.getInst().isFixed() for p in remain + loads):
            continue
        if sum(p.getIoType() == "OUTPUT" for p in remain) != 1:
            continue
        merged = span(remain + loads)
        old = span(src) + span(dst)
        if merged > min(old, bound):
            continue
        for pin in loads:
            pin.disconnect()
            pin.connect(parent)
        odb.dbInst_destroy(inst)
        odb.dbNet_destroy(branch)
        removed += 1
        saved += old - merged
    print(f"Collapsed {removed} fanout cells, saved {saved/block.getDefUnits():.1f} um HPWL")


@click.command()
@click.option("--distance", required=True, type=click.FloatRange(min=0))
@click_odb
def prune(reader, distance):
    prune_fanout(reader.block, distance, 8)


if __name__ == "__main__":
    prune()
