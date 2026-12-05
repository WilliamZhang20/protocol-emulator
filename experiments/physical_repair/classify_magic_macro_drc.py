#!/usr/bin/env python3
"""Classify Magic DRC marker centers against SRAM boxes from DEF/config + LEF."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

RECT_RE = re.compile(r"^\s*(-?[\d.]+)um\s+(-?[\d.]+)um\s+(-?[\d.]+)um\s+(-?[\d.]+)um\s*$")
DEF_UNITS_RE = re.compile(r"UNITS\s+DISTANCE\s+MICRONS\s+(\d+)\s*;", re.I)
DEF_MACRO_RE = re.compile(
    r"-\s+(\S+)\s+(RM_IHPSG13_1P_1024x8_c2_bm_bist)\s+"
    r"\+\s+(?:FIXED|PLACED|COVER)\s+\(\s*(-?\d+)\s+(-?\d+)\s*\)\s+(\w+)\s*;",
    re.I,
)
LEF_MACRO_RE = re.compile(r"\bMACRO\s+RM_IHPSG13_1P_1024x8_c2_bm_bist\b(.*?)\bEND\s+RM_IHPSG13_1P_1024x8_c2_bm_bist", re.S | re.I)
LEF_SIZE_RE = re.compile(r"\bSIZE\s+([\d.]+)\s+BY\s+([\d.]+)\s*;", re.I)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_macro_size(lef_path):
    content = lef_path.read_text(errors="replace")
    macro = LEF_MACRO_RE.search(content)
    if not macro:
        raise ValueError(f"SRAM macro not found in LEF: {lef_path}")
    size = LEF_SIZE_RE.search(macro.group(1))
    if not size:
        raise ValueError(f"SRAM SIZE not found in LEF: {lef_path}")
    return tuple(map(float, size.groups()))


def oriented_size(width, height, orientation):
    if orientation.upper() in {"E", "W", "FE", "FW"}:
        return height, width
    if orientation.upper() not in {"N", "S", "FN", "FS"}:
        raise ValueError(f"unsupported SRAM DEF orientation {orientation!r}")
    return width, height


def placements_from_def(path, width, height):
    text = path.read_text(errors="replace")
    units = DEF_UNITS_RE.search(text)
    if not units:
        raise ValueError(f"DEF distance units missing: {path}")
    scale = int(units.group(1))
    result = []
    for match in DEF_MACRO_RE.finditer(text):
        instance, _cell, xraw, yraw, orientation = match.groups()
        x, y = int(xraw) / scale, int(yraw) / scale
        w, h = oriented_size(width, height, orientation)
        result.append({"instance": instance, "orientation": orientation,
                       "box_um": [x, y, x + w, y + h]})
    if not result:
        raise ValueError(f"no SRAM macro placements found in DEF: {path}")
    return result


def placements_from_resolved(path, width, height):
    data = json.loads(path.read_text())
    macro = data["MACROS"]["RM_IHPSG13_1P_1024x8_c2_bm_bist"]
    result = []
    for instance, placement in macro["instances"].items():
        x, y = map(float, placement["location"])
        orientation = placement["orientation"]
        w, h = oriented_size(width, height, orientation)
        result.append({"instance": instance, "orientation": orientation,
                       "box_um": [x, y, x + w, y + h]})
    if not result:
        raise ValueError(f"no SRAM placements found in resolved config: {path}")
    return result


def parse_report(path):
    rules = {}
    rule = "(preamble)"
    for line in path.read_text(errors="replace").splitlines():
        rect = RECT_RE.match(line)
        if rect:
            rules.setdefault(rule, []).append(tuple(map(float, rect.groups())))
            continue
        stripped = line.strip()
        if (stripped and not stripped.startswith("-")
                and not stripped.startswith("[INFO]")
                and stripped not in {"tt_um_protocol_emulator", "RM_IHPSG13_1P_1024x8_c2_bm_bist"}):
            rule = stripped
    return rules


def classify(full_report, macro_report, placements, tolerance):
    full, macro = parse_report(full_report), parse_report(macro_report)
    regions = Counter()
    outside = []
    for rule, boxes in full.items():
        for box in boxes:
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            hits = [placement["instance"] for placement in placements
                    if placement["box_um"][0] - tolerance <= cx <= placement["box_um"][2] + tolerance
                    and placement["box_um"][1] - tolerance <= cy <= placement["box_um"][3] + tolerance]
            regions[tuple(hits)] += 1
            if not hits:
                outside.append({"rule": rule, "box_um": box})
    all_rules = sorted(set(full) | set(macro))
    comparison = {
        rule: {"full_chip_markers": len(full.get(rule, [])),
               "one_macro_markers": len(macro.get(rule, [])),
               "two_macro_markers": 2 * len(macro.get(rule, [])),
               "delta_from_two_macros": len(full.get(rule, [])) - 2 * len(macro.get(rule, []))}
        for rule in all_rules
    }
    total = sum(map(len, full.values()))
    return {"full_chip_raw_markers": total,
            "macro_report_raw_markers": sum(map(len, macro.values())),
            "marker_centers_per_macro": {p["instance"]: regions[(p["instance"],)] for p in placements},
            "marker_centers_outside_all_sram_boxes": sum(v for k, v in regions.items() if not k),
            "overlapping_or_ambiguous_centers": sum(v for k, v in regions.items() if len(k) > 1),
            "outside_examples": outside[:10],
            "per_rule": comparison}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("full_report", type=Path)
    parser.add_argument("macro_report", type=Path)
    parser.add_argument("--gds-file", type=Path,
                        help="Exact GDS scanned by Magic (for input provenance).")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--def-file", type=Path)
    source.add_argument("--resolved", type=Path)
    parser.add_argument("--lef", type=Path, default=Path(__file__).resolve().parents[2] / "macro/RM_IHPSG13_1P_1024x8_c2_bm_bist/RM_IHPSG13_1P_1024x8_c2_bm_bist.lef")
    parser.add_argument("--tolerance-um", type=float, default=0.02)
    args = parser.parse_args()
    width, height = read_macro_size(args.lef)
    placements = (placements_from_def(args.def_file, width, height) if args.def_file
                  else placements_from_resolved(args.resolved, width, height))
    placement_source = args.def_file or args.resolved
    result = {"full_report": str(args.full_report), "full_report_sha256": sha256(args.full_report),
              "macro_report": str(args.macro_report), "macro_report_sha256": sha256(args.macro_report),
              "placement_source": str(placement_source),
              "placement_source_sha256": sha256(placement_source),
              "lef": str(args.lef), "lef_sha256": sha256(args.lef),
              "center_tolerance_um": args.tolerance_um,
              "macro_size_um": [width, height], "placements": placements,
              "classification": classify(args.full_report, args.macro_report, placements, args.tolerance_um)}
    if args.gds_file:
        result["gds_file"] = str(args.gds_file)
        result["gds_sha256"] = sha256(args.gds_file)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
