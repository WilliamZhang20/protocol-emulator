# Put the FP_OBSTRUCTIONS placement blockages back after global placement
# (odb_mesh_regions.py removes them so the placer does not charge their
# area to every region); detailed placement then keeps cells out of them.
# With --drop-regions the mesh cell regions are removed here too: they then
# shape global placement only, and design repair and detailed placement are
# free to put buffers where there is room (the constrained run 9f0f9c8 filled
# its regions to 0.79 before repair added 10,803 buffers, and detailed
# placement failed, DPL-0017).
import json

import click
import odb
from reader import click_odb


@click.command()
@click.option("--obstructions", required=True, help="FP_OBSTRUCTIONS as JSON: [[x0, y0, x1, y1], ...] um")
@click.option("--enabled", default=1, type=int)
@click.option("--drop-regions", default=0, type=int, help="also remove the mesh cell regions")
@click_odb
def restore(reader, obstructions, enabled, drop_regions):
    if not enabled:
        print("[INFO] restore obstructions: mesh regions disabled; nothing to do")
        return
    block = reader.block
    dbu = block.getDefUnits()
    if drop_regions:
        regions = [r for r in block.getRegions() if r.getName().startswith("mesh_cell_")]
        members = 0
        for r in regions:
            for inst in list(r.getRegionInsts()):
                r.removeInst(inst)
                members += 1
            odb.dbRegion_destroy(r)
        print(f"[INFO] restore obstructions: {len(regions)} mesh cell regions removed ({members} instances freed) "
              "after global placement")
    boxes = json.loads(obstructions)
    existing = {
        (b.getBBox().xMin(), b.getBBox().yMin(), b.getBBox().xMax(), b.getBBox().yMax())
        for b in block.getBlockages()
    }
    already_present = 0
    restored = 0
    for x0, y0, x1, y1 in boxes:
        rect = tuple(int(round(v * dbu)) for v in (x0, y0, x1, y1))
        if rect in existing:
            already_present += 1
            continue
        odb.dbBlockage_create(block, *rect)
        existing.add(rect)
        restored += 1
    print(f"[INFO] restore obstructions: {restored} floorplan blockages restored; "
          f"{already_present} already present ({len(existing)} total)")


if __name__ == "__main__":
    restore()
