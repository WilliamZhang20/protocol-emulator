#!/usr/bin/env python3
"""Static preflight for the SRAM macro's LibreLane physical configuration.

Encodes the prism-style PDN topology: normal tile GeneratePDN, then
Project.ExtendPowerStripes rewrites crossing Metal4 stripes onto the
SRAM's LEF power columns (full-height VPWR/VGND).
"""

from __future__ import annotations

import json
import re
import struct
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "src" / "config.json"
MACRO_NAME = "RM_IHPSG13_1P_1024x8_c2_bm_bist"
CORE_X0, CORE_X1 = 2.88, 1721.28  # 13-openroad-floorplan rows
INSTANCES = {
    "fabric.memory.island[0].bank.ram.sram": [2.88, 81],
    "fabric.memory.island[1].bank.ram.sram": [1574.4, 81],
}
MACRO_DIR = ROOT / "macro" / MACRO_NAME
PDN_CONFIG_PATH = ROOT / "src" / "pdn_cfg.tcl"
PLUGIN_PATH = ROOT / "librelane_plugin_sram_pdn.py"
ODB_SCRIPT_PATH = ROOT / "odb_sram_stripes.py"


def gds_flattened_extents(path: Path) -> dict[int, list[float]]:
    """Flattened per-layer bounding boxes in um (reflection-aware SREFs)."""
    data = path.read_bytes()
    recs = []
    offset = 0
    while offset < len(data):
        require(offset + 4 <= len(data), f"truncated GDS record in {path}")
        header = data[offset:offset + 4]
        length, record_type, _ = struct.unpack(">HBB", header)
        require(
            length >= 4 and offset + length <= len(data),
            f"invalid GDS record in {path}",
        )
        recs.append((record_type, data[offset + 4:offset + length]))
        offset += length
    structs: dict[int, dict] = {}
    current = None
    for record_type, payload in recs:
        if record_type == 0x05:
            current = {"name": None, "bounds": [], "refs": []}
            structs[id(current)] = current
        elif record_type == 0x06 and current is not None:
            current["name"] = payload.rstrip(b"\x00").decode()
        elif record_type == 0x08 and current is not None:
            current["open_boundary"] = True
            current["boundary_layer"] = None
        elif (
            record_type == 0x0D
            and current is not None
            and current.get("open_boundary")
        ):
            current["boundary_layer"] = struct.unpack(">h", payload[:2])[0]
        elif (
            record_type == 0x10
            and current is not None
            and current.get("open_boundary")
            and current.get("boundary_layer") is not None
        ):
            nwords = len(payload) // 4
            points = struct.unpack(">" + "i" * nwords, payload)
            current["bounds"].append(
                (
                    current["boundary_layer"],
                    min(points[0::2]),
                    min(points[1::2]),
                    max(points[0::2]),
                    max(points[1::2]),
                )
            )
        elif record_type == 0x11 and current is not None:
            current["open_boundary"] = False
        elif record_type == 0x0A and current is not None:
            current["open_ref"] = {
                "name": None,
                "mirror": False,
                "placed": False,
            }
        elif (
            record_type == 0x1A
            and current is not None
            and current.get("open_ref") is not None
        ):
            flags = struct.unpack(">H", payload[:2])[0]
            current["open_ref"]["mirror"] = bool(flags & 0x8000)
        elif (
            record_type == 0x12
            and current is not None
            and current.get("open_ref") is not None
        ):
            current["open_ref"]["name"] = payload.rstrip(b"\x00").decode()
        elif (
            record_type == 0x10
            and current is not None
            and current.get("open_ref") is not None
        ):
            nwords = len(payload) // 4
            points = struct.unpack(">" + "i" * nwords, payload)
            ref = current["open_ref"]
            current["refs"].append(
                (ref["name"], points[0], points[1], ref["mirror"])
            )
            current["open_ref"] = None
    by_name = {s["name"]: s for s in structs.values()}
    memo: dict[str, dict[int, list[float]]] = {}

    def extents(name: str) -> dict[int, list[float]]:
        if name in memo:
            return memo[name]
        struct_def = by_name[name]
        out: dict[int, list[float]] = {}
        for layer, x0, y0, x1, y1 in struct_def["bounds"]:
            box = out.setdefault(
                layer,
                [float("inf"), float("inf"), float("-inf"), float("-inf")],
            )
            box[0] = min(box[0], x0)
            box[1] = min(box[1], y0)
            box[2] = max(box[2], x1)
            box[3] = max(box[3], y1)
        for child, dx, dy, mirror in struct_def["refs"]:
            require(
                child in by_name,
                f"GDS references unknown cell {child}",
            )
            for layer, box in extents(child).items():
                if mirror:
                    child_y0, child_y1 = -box[3], -box[2]
                else:
                    child_y0, child_y1 = box[1], box[3]
                merged = out.setdefault(
                    layer,
                    [
                        float("inf"),
                        float("inf"),
                        float("-inf"),
                        float("-inf"),
                    ],
                )
                merged[0] = min(merged[0], box[0] + dx)
                merged[1] = min(merged[1], child_y0 + dy)
                merged[2] = max(merged[2], box[2] + dx)
                merged[3] = max(merged[3], child_y1 + dy)
        memo[name] = out
        return out

    raw = extents(MACRO_NAME)
    return {
        layer: [v * 0.001 for v in box] for layer, box in raw.items()
    }


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"GDS configuration error: {message}")


def main() -> None:
    subprocess.run(["tclsh", ROOT / "test/check_paging_sdc.tcl", ROOT / "src/mesh_chip.sdc"], check=True)
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    require({"GRID12", "LUT_CASCADE"} == set(config["VERILOG_DEFINES"]), "wrong fabric")
    require((config["MESH_ROWS"], config["MESH_COLS"]) == (3, 4), "wrong grid size")
    require(config["MESH_SEED_PLACEMENT"] and config["MESH_REGIONS"]
            and config["MESH_REGION_GUIDANCE"] and config["MESH_SEED_SWITCHES"],
            "missing placement guides")
    zones = json.loads(config["MESH_SEED_ZONES"])
    io = next(z for z in zones if re.search(z["match"], "fabric.edge_units.seen"))
    require(io.get("direct_only"), "shared boot nets must not propagate pad ownership")
    left, bottom, right, top = io["box"]
    require(io["anchor"] == "seq" and 0 <= left < right <= 770 and 620 <= bottom < top <= 711,
            "protocol I/O must remain in the upper left")
    for i in range(2):
        ceiling = 711
        for row in range(-1, 3):
            net = (f"host.playback[{i}].slot" if row == -1
                   else f"fabric.array.island[{i}].row[{row}].held")
            guide = next(z for z in zones if re.search(z["match"], net))
            left, bottom, right, top = guide["box"]
            require(guide["anchor"] == "seq" and bottom < top <= ceiling
                    and (right < 862 if i == 0 else left > 862),
                    f"wrong island or row for {net}")
            ceiling = bottom
        checker = next(z for z in zones if re.search(z["match"], f"fabric.integrity[{i}].sequencer"))
        left, bottom, right, top = checker["box"]
        require(checker["name"] == f"integrity{i}" and checker["anchor"] == "seq"
                and 0 < bottom < top < 420 and 153 <= left < right <= 1571
                and (right <= 260 if i == 0 else left >= 1464),
                f"wrong integrity placement for island {i}")
        for suffix, name in (("bank.ram", "mem"), ("reader", "dma")):
            net = f"fabric.memory.island[{i}].{suffix}"
            zone = next(z for z in zones if re.search(z["match"], net))
            require(zone["name"] == name + str(i) and zone["anchor"] == "seq",
                    f"wrong guide for {net}")
    macro = config.get("MACROS", {}).get(MACRO_NAME)
    require(macro is not None, f"MACROS.{MACRO_NAME} is missing")
    require(set(macro.get("instances", {})) == set(INSTANCES), "expected exactly the two memory bank macros")
    for instance, location in INSTANCES.items():
        placement = macro["instances"][instance]
        require(placement.get("orientation") == "MX", f"{instance} must use MX")
        require(placement.get("location") == location, f"{instance} has unexpected placement")
    # The kept cells at the SRAM pins (src/sram_wrapper.v PIN_REG) sit
    # beside their pins, before design repair runs on the pin nets.
    sys.path.insert(0, str(ROOT / "tools"))
    import sram_pin_placement
    require(config.get("MANUAL_GLOBAL_PLACEMENTS") == sram_pin_placement.placements(),
            "MANUAL_GLOBAL_PLACEMENTS differs from tools/sram_pin_placement.py (run it with --write)")
    require(config.get("meta", {}).get("substituting_steps", {}).get("-OpenROAD.RepairDesignPostGPL")
            == "Odb.ManualGlobalPlacement", "the SRAM pin cells must be placed before RepairDesignPostGPL")
    require("sram_pin_cell" not in config.get("RSZ_DONT_TOUCH_RX", ""),
            "dont_touch SRAM pin cells block design repair of the nets they load (RSZ-3006)")
    require(not re.search(config.get("RSZ_DONT_TOUCH_RX") or "$^",
                          "fabric.fabric.switch_[8].slot[6].on.tb.switch_track_cell"),
            "switch track loads must accept repair buffers (RSZ-3006)")
    positions = list(INSTANCES.values())
    require(positions[0][0] + 146.88 < positions[1][0], "the SRAM macro footprints overlap")
    fp_obstructions = config.get("FP_OBSTRUCTIONS", [])
    # Each SRAM abuts its core edge (no trapped strip to the die edge) and keeps
    # a 3 um cell keepout on its inner edge.
    (x0, _), (x1, _) = positions
    require(x0 == CORE_X0 and round(x1 + 146.88, 2) == CORE_X1, "each SRAM must abut its core edge")
    for needed in ([round(x0 + 146.88, 2), 80.96, round(x0 + 149.88, 2), 419.96], [round(x1 - 3, 2), 80.96, x1, 419.96]):
        require(any(r[0] <= needed[0] and r[1] <= needed[1] and r[2] >= needed[2] and r[3] >= needed[3]
                    for r in fp_obstructions), f"missing SRAM inner-edge cell keepout {needed}")

    require(config.get("MESH_FP_OBSTRUCTIONS") == fp_obstructions,
            "restored inner-edge obstructions must match floorplanning")
    strips = config.get("GPL_BLOCKAGES", [])
    require(len(strips) == 2, "each SRAM needs a reserved pin strip")
    inset = json.loads(config["MESH_SEED_PE_INSET"])
    require(inset.get("owned_latches") and inset.get("anchors", 0) > 0
            and 0 < inset.get("state_percent", 0) <= 100
            and config["MESH_SEED_SWITCH_ANCHOR"] == "seq",
            "each PE needs its own state and latch anchors and each switch needs its sequential anchors")
    columns = inset["columns"]
    require(len(columns) == config["MESH_COLS"] and
            all(left < right for left, right in columns) and
            all(a[1] <= b[0] for a, b in zip(columns, columns[1:])),
            "placement columns must follow the mesh from west to east")
    west, east = sorted(strips)
    require(west[2] <= columns[0][0] and columns[-1][1] <= east[0],
            "PE and switch slots must clear both SRAM pin strips")
    for instance, (x, y) in INSTANCES.items():
        top = round(y + 336.46, 2)
        require(any(box[0] <= x and box[2] >= round(x + 146.88, 2)
                    and top <= box[1] <= top + 3 and box[3] >= top + 78
                    for box in strips), f"missing upper pin strip for {instance}")
        prefix = instance.removesuffix(".sram") + ".pin."
        for name, cell in config["MANUAL_GLOBAL_PLACEMENTS"].items():
            if name.startswith(prefix):
                _, row = cell["location"]
                require(top + 2.5 <= row and row + sram_pin_placement.ROW_H <= top + 81,
                        f"{name} outside the MX signal strip")

    routing_obs = config.get("ROUTING_OBSTRUCTIONS", [])
    for x, y in INSTANCES.values():
        for layer in ("Metal2", "Metal3", "Metal4"):
            body = [layer, x, y, round(x + 146.88, 2), round(y + 335.46, 2)]
            require(body in routing_obs, f"expected MX body obstruction {body}")
        hotspot = (round(x + 132.0, 2), round(y + 336.46, 2), round(x + 147.4, 2), round(y + 337.06, 2))
        covered = any(ob[0] == "Metal3" and ob[1] <= hotspot[0] and ob[2] <= hotspot[1]
                      and ob[3] >= hotspot[2] and ob[4] >= hotspot[3] for ob in routing_obs)
        require(covered, f"Metal3 keepout must cover SRAM hotspot {hotspot}")

    expected_views = {
        "gds": MACRO_DIR / f"{MACRO_NAME}.gds",
        "lef": MACRO_DIR / f"{MACRO_NAME}.lef",
        "spice": MACRO_DIR / f"{MACRO_NAME}.cdl",
    }
    for view, path in expected_views.items():
        require(path.is_file(), f"{view.upper()} view does not exist: {path}")
        require(macro.get(view), f"MACROS.{MACRO_NAME}.{view} is empty")

    lef = expected_views["lef"].read_text(encoding="utf-8")
    for pin, use in (
        ("VDD!", "POWER"),
        ("VDDARRAY!", "POWER"),
        ("VSS!", "GROUND"),
    ):
        require(f"PIN {pin}" in lef, f"SRAM LEF has no {pin} pin")
        require(
            f"USE {use} ;" in lef,
            f"SRAM LEF has no {use} pin declaration",
        )
    require(
        "LAYER Metal4 ;" in lef,
        "SRAM power geometry is not exposed on Metal4",
    )
    extents = gds_flattened_extents(expected_views["gds"])
    for layer in (16, 25):
        if layer in extents:
            x0, y0, x1, y1 = extents[layer]
            require(
                x0 >= 0 and y0 >= 0 and x1 <= 146.88 and y1 <= 336.46,
                f"SRAM GDS layer {layer} protrudes past the LEF boundary: "
                f"[{x0:.3f}, {y0:.3f}, {x1:.3f}, {y1:.3f}]",
            )

    hooks = set(config.get("PDN_MACRO_CONNECTIONS", []))
    for instance in INSTANCES:
        for hook in (f"{instance} VPWR VGND VDD! VSS!", f"{instance} VPWR VGND VDDARRAY! VSS!"):
            require(any(re.fullmatch(pattern, hook) for pattern in hooks), f"missing supply hook: {hook}")

    require(
        config.get("MAGIC_DRC_USE_GDS") in (0, False),
        "Magic must use the DEF/LEF view instead of rechecking "
        "foundry SRAM internals",
    )
    require(
        config.get("PDN_MULTILAYER") in (0, False),
        "PDN_MULTILAYER must be disabled for the Metal4-only grid",
    )
    require(
        config.get("PDN_CFG") == "dir::pdn_cfg.tcl",
        "custom PDN_CFG is not selected",
    )
    require(
        config.get("PDN_VERTICAL_LAYER") == "Metal4",
        "power pins must use Metal4",
    )
    require(
        config.get("ERROR_ON_PDN_VIOLATIONS") in (0, False),
        "ERROR_ON_PDN_VIOLATIONS must be 0 (pdngen runs before "
        "ExtendPowerStripes)",
    )
    # Prism-style signoff: Magic LEF-abstract OBS false positives on the
    # VDDARRAY! column are waived; KLayout DRC + LVS remain required.
    require(
        config.get("ERROR_ON_ILLEGAL_OVERLAPS") in (0, False),
        "ERROR_ON_ILLEGAL_OVERLAPS must be 0 (VDDARRAY! LEF OBS bar)",
    )
    require(
        config.get("RUN_MAGIC_DRC") in (0, False),
        "RUN_MAGIC_DRC must be 0 once illegal-overlap is waived",
    )
    require(
        config.get("RUN_KLAYOUT_DRC") in (1, True),
        "RUN_KLAYOUT_DRC must be on as the physical DRC signoff",
    )

    meta = config.get("meta", {})
    require(
        meta.get("flow") == "Classic",
        'meta.flow must be "Classic" when using substituting_steps '
        "(LibreLane: substituting_steps set with no flow)",
    )
    steps = meta.get("substituting_steps", {})
    require(
        steps.get("+OpenROAD.DetailedRouting") == "Project.LateRepair"
        and steps.get("+Project.LateRepair") == "Project.LateRoute",
        "run the electrical repair and reconnect changed nets before checking routing",
    )
    for name in ("librelane_plugin_postant_fanout.py", "repair_route_loads.tcl"):
        require((ROOT / name).is_file(), f"missing electrical repair file {name}")
    require(
        config.get("MAX_FANOUT_CONSTRAINT") == 8
        and config.get("GRT_RESIZER_SETUP_BUFFER_REMOVAL") is False,
        "preserve the IHP fanout limit and repaired buffer trees",
    )
    require(
        steps.get("+OpenROAD.GeneratePDN") == "Project.ExtendPowerStripes",
        "meta.substituting_steps must insert Project.ExtendPowerStripes "
        "after OpenROAD.GeneratePDN",
    )
    require(
        PLUGIN_PATH.is_file(),
        f"missing LibreLane plugin: {PLUGIN_PATH}",
    )
    plugin = PLUGIN_PATH.read_text(encoding="utf-8")
    require(
        "class ExtendPowerStripes" in plugin
        and 'id = "Project.ExtendPowerStripes"' in plugin,
        "plugin must register Project.ExtendPowerStripes",
    )
    require(
        "loads_repairing_escapes" in plugin or "BAD_ESCAPE" in plugin,
        "plugin must monkeypatch netgen JSON loads for IHP \\VDD! pins",
    )
    require(
        ODB_SCRIPT_PATH.is_file(),
        f"missing ODB script: {ODB_SCRIPT_PATH}",
    )
    odb = ODB_SCRIPT_PATH.read_text(encoding="utf-8")
    for needle in (
        "VDD!",
        "VDDARRAY!",
        "VSS!",
        "dbSBox_destroy",
        "dbSBox_create",
        "STRIPE",
        "on_sram_column",
        "tidy",
        "allocate_sram",
        "pair_gap",
        "complete_pairs",
        "obs_corridors",
        "partnered",
    ):
        require(needle in odb, f"odb_sram_stripes.py missing {needle!r}")

    pdn_config = PDN_CONFIG_PATH.read_text(encoding="utf-8")
    require(
        "PDN_VERTICAL_LAYER" in pdn_config or "-pins Metal4" in pdn_config,
        "PDN does not export Metal4-only power pins",
    )
    require(
        "TopMetal1" not in pdn_config,
        "custom PDN still routes on forbidden TopMetal1",
    )
    require(
        "define_pdn_grid" in pdn_config
        and "stdcell_grid" in pdn_config,
        "pdn_cfg.tcl must define the stdcell PDN grid",
    )
    # No manual SRAM bridge / feeder / jog rectangles.
    require(
        "dbSBox_create" not in pdn_config,
        "pdn_cfg.tcl must not invent manual Metal4 bridge boxes; "
        "ExtendPowerStripes owns SRAM column stripes",
    )
    require(
        "tt_attach_sram_pin" not in pdn_config,
        "dynamic ODB PDN helpers must not live in pdn_cfg.tcl",
    )
    for deprecated in (
        "FP_PDN_MULTILAYER",
        "FP_PDN_VPITCH",
        "FP_PDN_VWIDTH",
    ):
        require(
            deprecated not in config,
            f"deprecated setting remains: {deprecated}",
        )

    print("GDS SRAM/PDN configuration: PASS")
    print(
        "  topology: GeneratePDN + Project.ExtendPowerStripes "
        "(allocate_sram paired OBS-corridor Metal4)"
    )


if __name__ == "__main__":
    main()
