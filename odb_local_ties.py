"""Pair only dedicated inactive RESET_B ties after legalization."""

from collections import defaultdict

import click
import odb
from reader import click_odb


def position(pin):
    valid, x, y = pin.getAvgXY()
    if not valid:
        raise ValueError(f"Missing pin geometry on {pin.getInst().getName()}")
    return x, y


def span(*points):
    return sum(max(axis) - min(axis) for axis in zip(*points))


def reset_ties(block):
    for inst in block.getInsts():
        if inst.getMaster().getName() != "sg13cmos5l_tiehi":
            continue
        out = inst.findITerm("L_HI")
        net = out.getNet()
        if not net or net.getBTerms() or len(net.getITerms()) != 2:
            continue
        if net.getSigType() != "SIGNAL" or inst.isDoNotTouch() or net.isDoNotTouch():
            continue
        loads = [p for p in net.getITerms() if p.getMTerm().getName() == "RESET_B"]
        if len(loads) != 1:
            continue
        load = loads[0]
        sink = load.getInst()
        if sink.isDoNotTouch():
            continue
        if sink.getMaster().getName() not in (
            "sg13cmos5l_dlhrq_1",
            "sg13cmos5l_dfrbpq_1",
        ):
            continue
        if any(
            not inst.findITerm(p).getNet()
            or not sink.findITerm(p).getNet()
            or inst.findITerm(p).getNet().getName()
            != sink.findITerm(p).getNet().getName()
            for p in ("VDD", "VSS")
        ):
            continue
        yield inst, load


def pair(block, distance):
    limit = round(distance * block.getDefUnits())
    if limit < 1:
        raise ValueError("Tie span must be at least one database unit")
    candidates = sorted(reset_ties(block), key=lambda item: item[0].getName())
    drivers = [position(t.findITerm("L_HI")) for t, _ in candidates]
    loads = [position(p) for _, p in candidates]
    bins = defaultdict(list)
    edges = []
    for i, (tie, _) in enumerate(candidates):
        x, y = loads[i]
        a, b = x // limit, y // limit
        domain = tuple(tie.findITerm(pin).getNet().getName() for pin in ("VDD", "VSS"))
        for u in range(a - 1, a + 2):
            for v in range(b - 1, b + 2):
                for j in bins[domain, u, v]:
                    before = span(drivers[i], loads[i]) + span(drivers[j], loads[j])
                    for keep, drop in ((i, j), (j, i)):
                        after = span(drivers[keep], loads[i], loads[j])
                        if after <= min(limit, before):
                            edges.append((after - before, after, keep, drop))
        bins[domain, a, b].append(i)

    used = set()
    saved = 0
    for delta, _, keep, drop in sorted(edges):
        if keep in used or drop in used:
            continue
        retained = candidates[keep][0].findITerm("L_HI").getNet()
        obsolete, pin = candidates[drop]
        old = pin.getNet()
        pin.disconnect()
        pin.connect(retained)
        odb.dbInst_destroy(obsolete)
        odb.dbNet_destroy(old)
        if (
            len(retained.getITerms()) != 3
            or pin.getNet().getName() != retained.getName()
        ):
            raise RuntimeError("Invalid reset tie connection")
        used.update((keep, drop))
        saved -= delta
    print(
        f"Paired {len(used) // 2} of {len(candidates)} dedicated ties, "
        f"saved {saved / block.getDefUnits():.1f} um of pin HPWL"
    )


@click.command()
@click.option("--distance", type=click.FloatRange(min=0, min_open=True), required=True)
@click_odb
def local_ties(reader, distance):
    pair(reader.block, distance)


if __name__ == "__main__":
    local_ties()
