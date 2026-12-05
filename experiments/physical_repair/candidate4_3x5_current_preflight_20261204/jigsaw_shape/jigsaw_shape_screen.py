#!/usr/bin/env python3
"""Geometry-only variable-rectangle placement screen for the current 3x5 map.

Uses exact per-PE stdcell areas from the archived ODB region report; reserves
GPL's measured fixed blockage charge per region; avoids SRAM/placement keepouts;
and requires 26 um region-to-region channels. It searches variable aspect
ratios and coordinates with randomized greedy placement. No RTL/ODB/flow files
are changed. This is a packing/locality screen, not a physical result.
"""
import hashlib
import json
import math
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LOG = ROOT / "capacity_3016455" / "project-meshregions.log"
CONFIG = ROOT / "capacity_3016455" / "config.json"
SEED = 20261204
TRIALS = 1000
MAX_PARTIAL = 0
BACKTRACK_NODE_LIMIT = 50000
ROWS, COLS = 3, 5
CLEARANCE = 26.0
EDGE_PAD = CLEARANCE / 2
INFLATE_IN, LIMIT = 1.16, 0.85


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rect_overlap(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def union_area(rects, clip):
    clipped = [(max(clip[0], x0), max(clip[1], y0), min(clip[2], x1), min(clip[3], y1))
               for x0, y0, x1, y1 in rects]
    clipped = [r for r in clipped if r[2] > r[0] and r[3] > r[1]]
    xs = sorted({x for r in clipped for x in (r[0], r[2])})
    total = 0.0
    for x0, x1 in zip(xs, xs[1:]):
        ys = sorted((r[1], r[3]) for r in clipped if r[0] < x1 and r[2] > x0)
        if not ys:
            continue
        lo, hi = ys[0]
        cover = 0.0
        for a, b in ys[1:]:
            if a > hi:
                cover += hi - lo
                lo, hi = a, b
            else:
                hi = max(hi, b)
        total += (x1 - x0) * (cover + hi - lo)
    return total


def lef_size(path, master):
    text = Path(path).read_text(errors="ignore")
    m = re.search(rf"(?ms)^MACRO\s+{re.escape(master)}\s*$.*?^\s*SIZE\s+([\d.]+)\s+BY\s+([\d.]+)\s*;", text)
    if not m:
        raise RuntimeError(f"cannot find SIZE for {master} in {path}")
    return float(m.group(1)), float(m.group(2))


def inputs():
    log = LOG.read_text()
    areas = [float(x) for x in re.findall(r"cell \d+ assigned stdcell area ([\d.]+) um2", log)]
    baseline_boxes = [tuple(map(float, x)) for x in re.findall(
        r"box \(([-\d.]+), ([-\d.]+)\)-\(([-\d.]+), ([-\d.]+)\)", log)]
    cfg = json.loads(CONFIG.read_text())
    core = tuple(map(float, cfg["DIE_AREA"]))
    blockage_match = re.search(r"\[INFO\] mesh regions: core ([\d.]+) um2, blocked ([\d.]+) um2, fixed stdcell area ([\d.]+) um2 \(\d+ instances\), GPL blockage area ([\d.]+) um2", log)
    core_area, blocked_area, fixed_area, gpl_area = map(float, blockage_match.groups())
    macro_rects = []
    for master, spec in cfg["MACROS"].items():
        w, h = lef_size(spec["lef"][0].replace("/home/runner/pdk", "/scratch/wzhang20/eda/pdk_overlay"), master)
        for inst in spec["instances"].values():
            x, y = inst["location"]
            macro_rects.append((x, y, x + w, y + h))
    gpl_rects = [tuple(map(float, r)) for r in cfg["GPL_BLOCKAGES"]]
    fp_rects = [(2.88, 78.5, 152.76, 417.5), (1571.4, 78.5, 1721.28, 417.5)]
    obstacles = macro_rects + gpl_rects + fp_rects
    capacity_obstacles = macro_rects + fp_rects
    demands = [INFLATE_IN * a / LIMIT + gpl_area for a in areas]
    baseline_box_area = sum((r[2] - r[0]) * (r[3] - r[1]) for r in baseline_boxes)
    outside_area = float(re.search(r"cells [\d.]+ um2, outside ([\d.]+) um2", log).group(1))
    return areas, demands, core, core_area, blocked_area, fixed_area, gpl_area, obstacles, capacity_obstacles, macro_rects, baseline_box_area, outside_area


def edges():
    out = []
    for r in range(ROWS):
        for c in range(COLS):
            i = r * COLS + c
            if c + 1 < COLS:
                out.append((i, i + 1))
            if r + 1 < ROWS:
                out.append((i, i + COLS))
    return out


def pack(seed, areas, demands, core, capacity_obstacles, gpl_area):
    global MAX_PARTIAL
    rng = random.Random(seed)
    x0, y0, x1, y1 = core
    # GPL regions may span fixed macros/keepouts; the capacity gate charges
    # their local overlap and GPL's full per-region fixed-area charge.
    bays = [(x0 + EDGE_PAD, y0 + EDGE_PAD, x1 - EDGE_PAD, y1 - EDGE_PAD)]
    free = [[b] for b in bays]
    order = list(range(ROWS * COLS))
    order.sort(key=lambda i: (-demands[i], rng.random()))
    placed = {}
    for i in order:
        choices = []
        aspects = [0.45, .60, .75, .9, 1.0, 1.15, 1.35, 1.6, 1.9, 2.3, 2.8, 3.4]
        rng.shuffle(aspects)
        for extra_area in (0.0, 5000.0, 10000.0, 16000.0, 24000.0):
          for aspect in aspects:
            box_area = demands[i] + extra_area
            w, h = math.sqrt(box_area * aspect), math.sqrt(box_area / aspect)
            # Pack clearance-inflated envelopes; the actual GPL region is
            # inset by 13 um, leaving 26 um between actual neighboring boxes.
            ew, eh = w + CLEARANCE, h + CLEARANCE
            for bay, spaces in enumerate(free):
                for space in spaces:
                    dw, dh = space[2] - space[0] - ew, space[3] - space[1] - eh
                    if dw < -1e-6 or dh < -1e-6:
                        continue
                    for ex in {space[0], space[2] - ew}:
                      for ey in {space[1], space[3] - eh}:
                        x, y = ex + EDGE_PAD, ey + EDGE_PAD
                        box = (x, y, x + w, y + h)
                        capacity = w * h - union_area(capacity_obstacles, box) - gpl_area
                        util = INFLATE_IN * areas[i] / max(1, capacity)
                        if util > LIMIT + 1e-9:
                            continue
                        overlap_penalty = union_area(capacity_obstacles, box) * .001
                        randomized_fit = min(dw, dh) + .05 * max(dw, dh) + overlap_penalty + rng.uniform(0, 100)
                        choices.append((randomized_fit, max(dw, dh), bay, space, w, h, util, ex, ey))
        if not choices:
            MAX_PARTIAL = max(MAX_PARTIAL, len(placed))
            return None
        _, _, bay, space, w, h, _, ex, ey = min(choices, key=lambda v: (v[0], v[1]))
        ew, eh = w + CLEARANCE, h + CLEARANCE
        placed[i] = (ex + EDGE_PAD, ey + EDGE_PAD, ex + EDGE_PAD + w, ey + EDGE_PAD + h)
        used = (ex, ey, ex + ew, ey + eh)
        split = []
        for free_rect in free[bay]:
            if not rect_overlap(used, free_rect):
                split.append(free_rect)
                continue
            fx0, fy0, fx1, fy1 = free_rect
            if used[0] > fx0: split.append((fx0, fy0, used[0], fy1))
            if used[2] < fx1: split.append((used[2], fy0, fx1, fy1))
            if used[1] > fy0: split.append((fx0, fy0, fx1, used[1]))
            if used[3] < fy1: split.append((fx0, used[3], fx1, fy1))
        # Remove free rectangles contained by another rectangle.
        free[bay] = [a for j, a in enumerate(split) if not any(
            j != k and b[0] <= a[0] and b[1] <= a[1] and b[2] >= a[2] and b[3] >= a[3]
            for k, b in enumerate(split))]
    return placed


def pack_backtracking(areas, demands, core, capacity_obstacles, gpl_area):
    """Bounded edge-aligned DFS to avoid the greedy packer's dead-end bias."""
    global MAX_PARTIAL
    x0, y0, x1, y1 = core
    order = sorted(range(ROWS * COLS), key=lambda i: (-demands[i], -areas[i], i))
    placed = {}
    best = None
    nodes = 0
    aspects = (0.65, 0.85, 1.0, 1.2, 1.5, 2.0, 2.8)
    extras = (0.0, 5000.0, 10000.0, 15500.0)

    def visit(depth):
        nonlocal nodes, best
        global MAX_PARTIAL
        nodes += 1
        if nodes > BACKTRACK_NODE_LIMIT:
            return True
        if depth == len(order):
            MAX_PARTIAL = max(MAX_PARTIAL, len(placed))
            # Keep the first complete geometrically legal layout. The caller
            # independently applies region/outside capacity metrics.
            best = dict(placed)
            return True

        i = order[depth]
        right_edges = {x0 + EDGE_PAD}
        top_edges = {y0 + EDGE_PAD}
        for b in placed.values():
            right_edges.add(b[2] + CLEARANCE)
            top_edges.add(b[3] + CLEARANCE)

        shapes = []
        seen = set()
        for extra in extras:
            for aspect in aspects:
                box_area = demands[i] + extra
                w = math.sqrt(box_area * aspect)
                h = math.sqrt(box_area / aspect)
                for w, h in ((w, h), (h, w)):
                    key = (round(w, 3), round(h, 3))
                    if key not in seen:
                        seen.add(key)
                        shapes.append((extra, w, h))

        choices = []
        for extra, w, h in shapes:
            xs = set(right_edges)
            ys = set(top_edges)
            for b in placed.values():
                xs.add(b[0] - CLEARANCE - w)
                ys.add(b[1] - CLEARANCE - h)
            for ob in capacity_obstacles:
                xs.update((ob[2] + EDGE_PAD, ob[0] - EDGE_PAD - w))
                ys.update((ob[3] + EDGE_PAD, ob[1] - EDGE_PAD - h))
            for x in xs:
                if x < x0 + EDGE_PAD - 1e-6 or x + w > x1 - EDGE_PAD + 1e-6:
                    continue
                for y in ys:
                    if y < y0 + EDGE_PAD - 1e-6 or y + h > y1 - EDGE_PAD + 1e-6:
                        continue
                    box = (x, y, x + w, y + h)
                    if any(rect_overlap((x - CLEARANCE, y - CLEARANCE,
                                         x + w + CLEARANCE, y + h + CLEARANCE), b)
                           for b in placed.values()):
                        continue
                    capacity = w * h - union_area(capacity_obstacles, box) - gpl_area
                    if capacity <= 0 or INFLATE_IN * areas[i] / capacity > LIMIT + 1e-9:
                        continue
                    # Prefer small regions, then low obstacle overlap and
                    # positions near already placed graph neighbors.
                    cx, cy = x + w / 2, y + h / 2
                    locality = 0.0
                    for j, other in placed.items():
                        if abs(i - j) == COLS or (i // COLS == j // COLS and abs(i - j) == 1):
                            locality += abs(cx - (other[0] + other[2]) / 2) + abs(cy - (other[1] + other[3]) / 2)
                    penalty = union_area(capacity_obstacles, box)
                    choices.append((extra * 1000 + penalty * 0.01 + locality * 0.001,
                                    box))
        choices.sort(key=lambda item: item[0])
        for _, box in choices:
            placed[i] = box
            MAX_PARTIAL = max(MAX_PARTIAL, len(placed))
            stop = visit(depth + 1)
            if best is not None:
                return True
            del placed[i]
            if stop:
                return True
        return False

    visit(0)
    return best, nodes


def metrics(boxes, areas, demands, core, core_area, blocked_area, gpl_area, fixed_area, macro_rects):
    es = edges()
    dist = []
    for a, b in es:
        aa, bb = boxes[a], boxes[b]
        ca = ((aa[0] + aa[2]) / 2, (aa[1] + aa[3]) / 2)
        cb = ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2)
        dist.append(abs(ca[0] - cb[0]) + abs(ca[1] - cb[1]))
    total_box = sum((b[2] - b[0]) * (b[3] - b[1]) for b in boxes.values())
    fixed_overlap = sum(union_area(macro_rects, b) for b in boxes.values())
    local_util = [INFLATE_IN * areas[i] /
                  max(1, (b[2] - b[0]) * (b[3] - b[1]) - union_area(macro_rects + [(2.88, 78.5, 152.76, 417.5), (1571.4, 78.5, 1721.28, 417.5)], b) - gpl_area)
                  for i, b in boxes.items()]
    outside = core_area - blocked_area - gpl_area - total_box - max(0, fixed_area - fixed_overlap)
    log = LOG.read_text()
    free = float(re.search(r"cells [\d.]+ um2, outside ([\d.]+) um2", log).group(1))
    outside_util = 1.26 * free / max(1, outside)
    return {
        "mean_edge_manhattan_um": sum(dist) / len(dist),
        "p95_edge_manhattan_um_nearest_rank": sorted(dist)[math.ceil(.95 * len(dist)) - 1],
        "max_edge_manhattan_um": max(dist),
        "box_area_um2": total_box,
        "outside_capacity_um2_estimate": outside,
        "outside_utilization_estimate": outside_util,
        "max_region_utilization_estimate": max(local_util),
        "region_utilization_cv_estimate": (math.sqrt(sum((x - sum(local_util)/len(local_util))**2 for x in local_util)/len(local_util)) / (sum(local_util)/len(local_util))),
    }


def main():
    areas, demands, core, core_area, blocked, fixed, gpl, obstacles, capacity_obstacles, macros, baseline_box_area, baseline_outside = inputs()
    out = HERE / "jigsaw_shape_screen.json"
    backtracking_only = "--backtracking-only" in sys.argv
    prior = json.loads(out.read_text()) if backtracking_only and out.exists() else None
    candidates = list(prior.get("pareto_sample", [])) if prior else []
    packed_count = prior.get("geometrically_packed_layouts", 0) if prior else 0
    if not backtracking_only:
      for trial in range(TRIALS):
        boxes = pack(SEED + trial, areas, demands, core, capacity_obstacles, gpl)
        if boxes is None:
            continue
        packed_count += 1
        m = metrics(boxes, areas, demands, core, core_area, blocked, gpl, fixed, macros)
        if m["max_region_utilization_estimate"] <= LIMIT and m["outside_utilization_estimate"] <= .85:
            candidates.append({"trial": trial, "boxes": {str(k): list(v) for k, v in boxes.items()}, "metrics": m})
    backtracked, backtracking_nodes = pack_backtracking(areas, demands, core,
                                                        capacity_obstacles, gpl)
    backtracking_metrics = None
    if backtracked:
        candidate_metrics = metrics(backtracked, areas, demands, core, core_area,
                                    blocked, gpl, fixed, macros)
        backtracking_metrics = {"boxes": {str(k): list(v) for k, v in backtracked.items()},
                                "metrics": candidate_metrics,
                                "passes_capacity_estimates": candidate_metrics["max_region_utilization_estimate"] <= LIMIT and candidate_metrics["outside_utilization_estimate"] <= .85}
    candidates.sort(key=lambda p: (p["metrics"]["mean_edge_manhattan_um"],
                                   p["metrics"]["region_utilization_cv_estimate"]))
    result = prior or {
        "scope": "Variable rectangle jigsaw packing screen; randomized greedy geometry only. No RTL, GPL, routing, timing, or signoff run.",
        "capacity_source_sha256": sha(LOG), "config_sha256": sha(CONFIG),
        "screen_script_sha256": sha(Path(__file__)),
        "seed": SEED, "trials": TRIALS, "clearance_um": CLEARANCE,
        "core_um": core, "cell_areas_um2": areas, "required_region_area_estimate_um2": demands,
        "required_region_area_total_um2": sum(demands),
        "rowflex_baseline_box_area_um2": baseline_box_area,
        "rowflex_baseline_outside_logic_area_um2": baseline_outside,
        "rowflex_baseline_geometric_outside_capacity_um2": core_area - blocked - gpl - baseline_box_area,
        "max_box_area_at_0p85_outside_util_um2": core_area - blocked - gpl - 1.26 * baseline_outside / .85,
        "macro_and_keepout_rectangles_um": obstacles,
        "feasible_layouts": len(candidates), "geometrically_packed_layouts": packed_count,
        "max_regions_packed_before_failure": MAX_PARTIAL,
        "best_locality_candidate": candidates[0] if candidates else None,
        "pareto_sample": candidates[:20],
        "limitations": [
            "Greedy randomized search is not globally optimal and does not guarantee a legal region-aware GPL placement.",
            "Capacity estimate follows the current GPL fixed-area accounting; physical source has no placement or routing run for these boxes.",
            "Unweighted structural mesh edges stand in for workload traffic because the required workload contract is not frozen.",
            "A promising screen still requires matched GPL, full PNR, routed timing, and signoff on exact source/GDS hashes."
        ]
      }
    result.update({
        "screen_script_sha256": sha(Path(__file__)),
        "backtracking_node_limit": BACKTRACK_NODE_LIMIT,
        "backtracking_nodes_visited": backtracking_nodes,
        "backtracking_max_regions_packed": MAX_PARTIAL,
        "backtracking_candidate": backtracking_metrics,
    })
    out.write_text(json.dumps(result, indent=2) + "\n")
    print("feasible", len(candidates), "of", TRIALS)
    print("backtracking nodes", backtracking_nodes, "candidate", bool(backtracked))
    if candidates:
        print(json.dumps(candidates[0]["metrics"], indent=2))
        print("wrote", out)

if __name__ == "__main__":
    main()
