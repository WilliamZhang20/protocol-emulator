# Mark every MANUAL_GLOBAL_PLACEMENTS instance FIRM before detailed placement.
# Odb.ManualGlobalPlacement leaves them PLACED, so the legalizer moved them
# together with the fabric cells global placement had put under the SRAMs
# (171 of the 394 pin cells moved up to 22.5 um, which broke each input's
# flop -> delay chain -> pin column; local replay of run 46580430142). FIRM
# cells are fixed for the legalizer, which moves the other cells instead.
import json

import click
from reader import click_odb


@click.command()
@click.option("--placements", required=True, help="MANUAL_GLOBAL_PLACEMENTS instance names as a JSON list")
@click.option(
    "--sram-bist-tie-placements",
    required=True,
    help="Post-repair SRAM BIST tie instance names mapped to location objects",
)
@click_odb
def firm(reader, placements, sram_bist_tie_placements):
    names = {reader.escape_verilog_name(n) for n in json.loads(placements)}
    tie_placements = {
        reader.escape_verilog_name(n): value
        for n, value in json.loads(sram_bist_tie_placements).items()
    }
    done = 0
    ties_done = 0
    for inst in reader.block.getInsts():
        if inst.getName() in names:
            inst.setPlacementStatus("FIRM")
            done += 1
        tie = tie_placements.get(inst.getName())
        if tie is not None:
            location = tie["location"]
            if len(location) != 2:
                raise click.ClickException(f"invalid SRAM BIST tie placement for {inst.getName()}: {tie}")
            dbu = reader.block.getDefUnits()
            inst.setLocation(round(float(location[0]) * dbu), round(float(location[1]) * dbu))
            inst.setPlacementStatus("FIRM")
            ties_done += 1
    if not names or done != len(names):
        print(f"[ERROR] firm placements: {len(names) - done} of {len(names)} instances not found")
        raise SystemExit(1)
    if ties_done != len(tie_placements):
        print(f"[ERROR] SRAM BIST tie placements: {len(tie_placements) - ties_done} of {len(tie_placements)} instances not found")
        raise SystemExit(1)
    print(f"[INFO] firm placements: {done} instances FIRM")
    print(f"[INFO] SRAM BIST ties: {ties_done} recreated instances relocated and FIRM")


if __name__ == "__main__":
    firm()
