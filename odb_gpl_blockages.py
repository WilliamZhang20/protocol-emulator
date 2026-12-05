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


@click.command()
@click.option("--mode", type=click.Choice(["add", "remove"]), required=True)
@click.option("--rects", required=True, help="JSON list of [x0, y0, x1, y1] in um")
@click_odb
def main(reader, mode, rects):
    block = reader.block
    dbu = block.getDefUnits()
    boxes = [tuple(int(round(v * dbu)) for v in r) for r in json.loads(rects)]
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
