# Placement blockages that hold for global placement only.
#
# --mode add     create a placement blockage for each rectangle
# --mode remove  delete the blockages at exactly those rectangles
#
# librelane_plugin_gpl_blockages.py runs `add` before global placement and
# `remove` after it, so the placer keeps free logic out of the rectangles
# while the cells placed there by hand (the SRAM pin chains) stay legal for
# detailed placement.
import json

import click
import odb
from reader import click_odb


HOLD = "gplhold_"


@click.command()
@click.option("--mode", type=click.Choice(["add", "remove"]), required=True)
@click.option("--rects", required=True, help="JSON list of [x0, y0, x1, y1] in um")
@click.option("--as-cells", default=0, type=int,
              help="1: cover the rectangles with fixed, unconnected placeholder instances instead of "
                   "blockages. The global placer charges a blockage to every placement region; a fixed "
                   "instance only where it sits.")
@click.option("--cell-master", default="sg13cmos5l_dfrbpq_1")
@click_odb
def main(reader, mode, rects, as_cells, cell_master):
    block = reader.block
    dbu = block.getDefUnits()
    boxes = [tuple(int(round(v * dbu)) for v in r) for r in json.loads(rects)]
    if as_cells:
        if mode == "add":
            master = reader.db.findMaster(cell_master)
            if master is None:
                raise SystemExit(f"gpl blockages: no master {cell_master}")
            w, h = master.getWidth(), master.getHeight()
            made = 0
            for x0, y0, x1, y1 in boxes:
                y = y0
                while y + h <= y1:
                    x = x0
                    while x + w <= x1:
                        inst = odb.dbInst_create(block, master, f"{HOLD}{made}")
                        inst.setLocation(x, y)
                        inst.setPlacementStatus("FIRM")
                        made += 1
                        x += w
                    y += h
            print(f"[INFO] gpl blockages: {len(boxes)} rectangles covered by {made} fixed {cell_master} placeholders")
            return
        held = [i for i in block.getInsts() if i.getName().startswith(HOLD)]
        for inst in held:
            odb.dbInst_destroy(inst)
        left = sum(1 for i in block.getInsts() if i.getName().startswith(HOLD))
        print(f"[INFO] gpl blockages: {len(held)} placeholders removed")
        if left or not held:
            raise SystemExit(f"gpl blockages: {left} placeholders left, {len(held)} removed")
        return
    if mode == "add":
        for box in boxes:
            odb.dbBlockage_create(block, *box)
        print(f"[INFO] gpl blockages: {len(boxes)} added")
        return
    removed = 0
    for blockage in list(block.getBlockages()):
        b = blockage.getBBox()
        if (b.xMin(), b.yMin(), b.xMax(), b.yMax()) in boxes:
            odb.dbBlockage_destroy(blockage)
            removed += 1
    print(f"[INFO] gpl blockages: {removed} of {len(boxes)} removed")
    if removed != len(boxes):
        raise SystemExit("gpl blockages: not every blockage was found")


if __name__ == "__main__":
    main()
