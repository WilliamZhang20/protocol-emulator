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
    # Switch anchors (odb_mesh_regions.py --seed-switch-anchor) hold their
    # cells FIRM through global placement only: free them here, before
    # detailed placement and repair.
    freed = 0
    for inst in block.getInsts():
        prop = odb.dbBoolProperty_find(inst, "mesh_anchor")
        if prop is not None:
            inst.setPlacementStatus("PLACED")
            odb.dbProperty_destroy(prop)
            freed += 1
    if freed:
        print(f"[INFO] restore obstructions: {freed} switch anchors freed after global placement")
    if drop_regions:
        # Groups first (odb_mesh_regions.py puts each cell's instances in a
        # group on its region), then the regions; then check nothing is left.
        groups = [g for g in block.getGroups() if g.getName().startswith("mesh_cell_")]
        grouped = 0
        for g in groups:
            for inst in list(g.getInsts()):
                g.removeInst(inst)
                grouped += 1
            odb.dbGroup_destroy(g)
        print(f"[INFO] restore obstructions: {len(groups)} mesh cell groups removed ({grouped} instances)")
        regions = [r for r in block.getRegions() if r.getName().startswith("mesh_cell_")]
        members = 0
        for r in regions:
            for inst in list(r.getRegionInsts()):
                r.removeInst(inst)
                members += 1
            odb.dbRegion_destroy(r)
        print(f"[INFO] restore obstructions: {len(regions)} mesh cell regions removed ({members} instances freed) "
              "after global placement")
        left_regions = [r.getName() for r in block.getRegions() if r.getName().startswith("mesh_cell_")]
        left_groups = [g.getName() for g in block.getGroups() if g.getName().startswith("mesh_cell_")]
        left_insts = sum(1 for i in block.getInsts() if i.getRegion() is not None or i.getGroup() is not None)
        if left_regions or left_groups or left_insts:
            raise SystemExit(f"[ERROR] restore obstructions: regions {left_regions[:3]}, groups {left_groups[:3]} "
                             f"or {left_insts} instance memberships remain after removal")
        print("[INFO] restore obstructions: verified no mesh regions, groups or memberships remain")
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
