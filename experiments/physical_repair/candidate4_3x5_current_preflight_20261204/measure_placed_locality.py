#!/usr/bin/env python3
"""Measure PE-group standard-cell centroids and logical-neighbor spacing in DEF."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def parse_lef(path):
    text = path.read_text(errors="replace")
    result = {}
    macro = re.compile(r"(?m)^MACRO\s+(\S+)(.*?)(?=^END\s+\1\s*$)", re.S | re.M)
    size = re.compile(r"(?m)^\s*SIZE\s+([0-9.]+)\s+BY\s+([0-9.]+)\s*;")
    for match in macro.finditer(text):
        dims = size.search(match.group(2))
        if dims:
            result[match.group(1)] = (float(dims.group(1)), float(dims.group(2)))
    return result


def parse_def(path, areas, rows, cols):
    text = path.read_text(errors="replace")
    section = re.search(r"(?ms)^COMPONENTS\s+\d+\s*;(.*?)^END COMPONENTS", text)
    if not section:
        raise ValueError(f"no COMPONENTS section in {path}")
    component = re.compile(
        r"^[ \t]*-[ \t]+(\S+)[ \t]+(\S+)[^\n]*?\+[ \t]+PLACED[ \t]+\([ \t]*(\d+)[ \t]+(\d+)[ \t]*\)[ \t]+(\S+)",
        re.M,
    )
    group = re.compile(r"fabric\.fabric\.cells\\\[(\d+)\\\]")
    buckets = [[] for _ in range(rows * cols)]
    missing = set()
    for match in component.finditer(section.group(1)):
        name, master, x, y, orient = match.groups()
        cell_match = group.search(name)
        if not cell_match:
            continue
        cell = int(cell_match.group(1))
        if cell >= len(buckets):
            continue
        dims = areas.get(master)
        if dims is None:
            missing.add(master)
            continue
        width, height = dims
        if orient in ("E", "W", "FE", "FW"):
            width, height = height, width
        buckets[cell].append((int(x), int(y), width, height))
    if missing:
        raise ValueError(f"unmatched LEF masters: {sorted(missing)}")

    cells = []
    for cell, instances in enumerate(buckets):
        area = sum(w * h for _, _, w, h in instances)
        if area == 0:
            cells.append({"cell": cell, "instance_count": 0, "area_um2": 0,
                          "centroid_um": None, "bbox_um": None,
                          "bbox_area_um2": None, "bbox_utilization": None,
                          "bbox_aspect_ratio": None})
            continue
        cx = sum((x + w * 500) * w * h for x, _, w, h in instances) / area / 1000
        cy = sum((y + h * 500) * w * h for _, y, w, h in instances) / area / 1000
        x0 = min(x for x, _, _, _ in instances)
        y0 = min(y for _, y, _, _ in instances)
        x1 = max(x + w for x, _, w, _ in instances)
        y1 = max(y + h for _, y, _, h in instances)
        bbox_width, bbox_height = (x1 - x0) / 1000, (y1 - y0) / 1000
        bbox_area = bbox_width * bbox_height
        cells.append({"cell": cell, "instance_count": len(instances),
                      "area_um2": area, "centroid_um": [cx, cy],
                      "bbox_um": [x0 / 1000, y0 / 1000, x1 / 1000, y1 / 1000],
                      "bbox_area_um2": bbox_area,
                      "bbox_utilization": area / bbox_area,
                      "bbox_aspect_ratio": max(bbox_width, bbox_height) /
                      min(bbox_width, bbox_height)})
    return cells


def measure_equal_area_density(path, areas, core_bbox, rows, cols):
    x0, y0, x1, y1 = core_bbox
    bin_width, bin_height = (x1 - x0) / cols, (y1 - y0) / rows
    bins = [[{"area_um2": 0.0, "instance_count": 0} for _ in range(cols)]
            for _ in range(rows)]
    text = path.read_text(errors="replace")
    section = re.search(r"(?ms)^COMPONENTS\s+\d+\s*;(.*?)^END COMPONENTS", text)
    if not section:
        raise ValueError(f"no COMPONENTS section in {path}")
    component = re.compile(
        r"^[ \t]*-[ \t]+(\S+)[ \t]+(\S+)[^\n]*?\+[ \t]+PLACED[ \t]+\([ \t]*(\d+)[ \t]+(\d+)[ \t]*\)[ \t]+(\S+)",
        re.M,
    )
    unknown = {}
    for match in component.finditer(section.group(1)):
        _, master, x, y, orient = match.groups()
        dims = areas.get(master)
        if dims is None:
            unknown[master] = unknown.get(master, 0) + 1
            continue
        width, height = dims
        if orient in ("E", "W", "FE", "FW"):
            width, height = height, width
        cx, cy = (int(x) + width * 500) / 1000, (int(y) + height * 500) / 1000
        col = min(cols - 1, max(0, int((cx - x0) / bin_width)))
        row = min(rows - 1, max(0, int((cy - y0) / bin_height)))
        bins[row][col]["area_um2"] += width * height
        bins[row][col]["instance_count"] += 1
    cell_area = bin_width * bin_height
    densities = []
    result = []
    for row, row_bins in enumerate(bins):
        for col, item in enumerate(row_bins):
            utilization = item["area_um2"] / cell_area
            densities.append(utilization)
            result.append({"row": row, "col": col, "area_um2": item["area_um2"],
                           "instance_count": item["instance_count"],
                           "stdcell_utilization": utilization})
    mean_density = sum(densities) / len(densities)
    return {
        "method": "Equal-area core grid; placed standard-cell area is assigned by instance center. Macros/unmodeled LEF masters are excluded from numerator; full core area remains in denominator.",
        "core_bbox_um": core_bbox,
        "grid_rows": rows,
        "grid_cols": cols,
        "bin_width_um": bin_width,
        "bin_height_um": bin_height,
        "bins": result,
        "stdcell_utilization_summary": {
            "mean": mean_density,
            "min": min(densities),
            "max": max(densities),
            "population_sd": math.sqrt(sum((x - mean_density) ** 2 for x in densities) / len(densities)),
            "coefficient_of_variation": math.sqrt(sum((x - mean_density) ** 2 for x in densities) / len(densities)) / mean_density if mean_density else None,
        },
        "unmodeled_master_counts_excluded_from_numerator": unknown,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--def-file", type=Path, required=True)
    parser.add_argument("--lef-file", type=Path, required=True)
    parser.add_argument("--rows", type=int, default=3)
    parser.add_argument("--cols", type=int, default=5)
    parser.add_argument("--core-metrics", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    areas = parse_lef(args.lef_file)
    cells = parse_def(args.def_file, areas, args.rows, args.cols)
    coords = {item["cell"]: item["centroid_um"] for item in cells
              if item["centroid_um"] is not None}
    horizontal, vertical = [], []
    for row in range(args.rows):
        for col in range(args.cols):
            cell = row * args.cols + col
            if col + 1 < args.cols and cell in coords and cell + 1 in coords:
                horizontal.append({"cells": [cell, cell + 1],
                                   "distance_um": math.dist(coords[cell], coords[cell + 1])})
            below = cell + args.cols
            if row + 1 < args.rows and cell in coords and below in coords:
                vertical.append({"cells": [cell, below],
                                 "distance_um": math.dist(coords[cell], coords[below])})
    distances = [item["distance_um"] for item in horizontal + vertical]
    if not distances:
        raise ValueError("no adjacent active PE centroids were found")
    mean = sum(distances) / len(distances)
    ordered = sorted(distances)
    median = (ordered[len(ordered) // 2 - 1] + ordered[len(ordered) // 2]) / 2 \
        if len(ordered) % 2 == 0 else ordered[len(ordered) // 2]
    p95 = ordered[math.ceil(0.95 * len(ordered)) - 1]
    result = {
        "scope": "PE-group standard-cell bbox, area-weighted centroid, and logical-neighbor spacing from detailed-placement DEF; physical placement geometry, not routed communication locality or signoff.",
        "rows": args.rows,
        "cols": args.cols,
        "parser_path": str(Path(__file__).resolve()),
        "parser_sha256": sha256(Path(__file__).resolve()),
        "def_path": str(args.def_file),
        "def_sha256": sha256(args.def_file),
        "lef_path": str(args.lef_file),
        "lef_sha256": sha256(args.lef_file),
        "cells": cells,
        "logical_horizontal_neighbor_distances": horizontal,
        "logical_vertical_neighbor_distances": vertical,
        "logical_neighbor_distance_summary_um": {
            "count": len(distances),
            "mean": mean,
            "median": median,
            "p95_nearest_rank": p95,
            "min": min(distances),
            "max": max(distances),
            "population_sd": math.sqrt(sum((x - mean) ** 2 for x in distances) / len(distances)),
        },
    }
    if args.core_metrics:
        state = json.loads(args.core_metrics.read_text())
        bbox = [float(x) for x in state["metrics"]["design__core__bbox"].split()]
        result["equal_area_core_grid_stdcell_density"] = measure_equal_area_density(
            args.def_file, areas, bbox, args.rows, args.cols)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(args.output)
    print(json.dumps(result["logical_neighbor_distance_summary_um"], sort_keys=True))


if __name__ == "__main__":
    main()
