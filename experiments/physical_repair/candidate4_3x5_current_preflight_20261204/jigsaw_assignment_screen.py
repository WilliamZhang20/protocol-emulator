#!/usr/bin/env python3
"""Pareto screen logical PE-to-region assignments on the 3x5 row-flex boxes.

This is a geometry-only experiment: it permutes 15 PE groups among the
existing unequal row-flex region boxes, enforces the preflight GPL utilization
limit, and measures unweighted logical-mesh edge distance versus utilization
balance. It does not modify RTL or prove post-placement/routed locality.
"""
import hashlib
import json
import math
import random
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
LOG = ROOT / "capacity_3016455" / "project-meshregions.log"
RTL = ROOT.parents[2] / "src" / "mesh.v"
ROWS, COLS = 3, 5
INFLATE = 1.16
LIMIT = 0.85
SEED = 20261204
SWEEPS = 24
STEPS = 25000
LAMBDA_VALUES = (0.0, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 4.0)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_regions(path):
    pattern = re.compile(
        r"cell (\d+) \(row (\d+), col (\d+)\): \d+ instances, (\d+) um2, "
        r"box \(([-\d.]+), ([-\d.]+)\)-\(([-\d.]+), ([-\d.]+)\), "
        r"fixed overlap ([-\d.]+) um2, movable capacity ([-\d.]+) um2, "
        r"GPL utilization estimate ([\d.]+)"
    )
    text = path.read_text()
    rows = {}
    for m in pattern.finditer(text):
        cell, row, col, area, x0, y0, x1, y1, fixed, capacity, util = m.groups()
        cell = int(cell)
        rows[cell] = {
            "row": int(row), "col": int(col), "area_um2": float(area),
            "box_um": [float(x0), float(y0), float(x1), float(y1)],
            "box_center_um": [(float(x0) + float(x1)) / 2,
                              (float(y0) + float(y1)) / 2],
            "fixed_overlap_um2": float(fixed),
            "movable_capacity_um2": float(capacity),
            "baseline_utilization": float(util),
        }
    if len(rows) != ROWS * COLS:
        raise RuntimeError(f"expected 15 row-flex regions, parsed {len(rows)}")
    return rows


REGIONS = read_regions(LOG)
AREAS = [REGIONS[i]["area_um2"] for i in range(ROWS * COLS)]
CAPACITIES = [REGIONS[i]["movable_capacity_um2"] for i in range(ROWS * COLS)]
CENTERS = [REGIONS[i]["box_center_um"] for i in range(ROWS * COLS)]
EDGES = []
for r in range(ROWS):
    for c in range(COLS):
        i = r * COLS + c
        if c + 1 < COLS:
            EDGES.append((i, i + 1))
        if r + 1 < ROWS:
            EDGES.append((i, i + COLS))


def metrics(block_to_slot):
    util = [INFLATE * AREAS[block] / CAPACITIES[slot]
            for block, slot in enumerate(block_to_slot)]
    if max(util) > LIMIT + 1e-9:
        return None
    d = []
    for a, b in EDGES:
        pa, pb = CENTERS[block_to_slot[a]], CENTERS[block_to_slot[b]]
        d.append(abs(pa[0] - pb[0]) + abs(pa[1] - pb[1]))
    mean_d = sum(d) / len(d)
    mean_u = sum(util) / len(util)
    cv = math.sqrt(sum((x - mean_u) ** 2 for x in util) / len(util)) / mean_u
    ordered = sorted(d)
    return {
        "mean_edge_manhattan_um": mean_d,
        "median_edge_manhattan_um": (ordered[10] + ordered[11]) / 2,
        "p95_edge_manhattan_um_nearest_rank": ordered[math.ceil(0.95 * len(ordered)) - 1],
        "max_edge_manhattan_um": max(d),
        "region_utilization_cv": cv,
        "mean_region_utilization": mean_u,
        "max_region_utilization": max(util),
        "region_utilization_by_block": util,
    }


def pareto(items):
    out = []
    for item in items:
        m = item["metrics"]
        dominated = any(
            other is not item
            and other["metrics"]["mean_edge_manhattan_um"] <= m["mean_edge_manhattan_um"]
            and other["metrics"]["region_utilization_cv"] <= m["region_utilization_cv"]
            and (other["metrics"]["mean_edge_manhattan_um"] < m["mean_edge_manhattan_um"]
                 or other["metrics"]["region_utilization_cv"] < m["region_utilization_cv"])
            for other in items
        )
        if not dominated:
            out.append(item)
    return sorted(out, key=lambda x: (x["metrics"]["mean_edge_manhattan_um"],
                                      x["metrics"]["region_utilization_cv"]))


def search():
    rng = random.Random(SEED)
    candidates = {tuple(range(ROWS * COLS))}
    lambdas = [LAMBDA_VALUES[i % len(LAMBDA_VALUES)] for i in range(SWEEPS)]
    for sweep, weight in enumerate(lambdas):
        current = list(range(ROWS * COLS))
        # Jitter the seed to explore a different feasible part of the space.
        for _ in range(80):
            a, b = rng.sample(range(ROWS * COLS), 2)
            trial = current[:]
            trial[a], trial[b] = trial[b], trial[a]
            if metrics(trial) is not None:
                current = trial
        current_metrics = metrics(current)
        best_distance = metrics(list(range(ROWS * COLS)))["mean_edge_manhattan_um"]
        baseline_cv = metrics(list(range(ROWS * COLS)))["region_utilization_cv"]

        def cost(m):
            return m["mean_edge_manhattan_um"] / best_distance + \
                weight * m["region_utilization_cv"] / baseline_cv

        best = (cost(current_metrics), current[:])
        for step in range(STEPS):
            temp = 0.08 * (1.0 - step / STEPS) + 0.0005
            a, b = rng.sample(range(ROWS * COLS), 2)
            trial = current[:]
            trial[a], trial[b] = trial[b], trial[a]
            m = metrics(trial)
            if m is None:
                continue
            old_cost, new_cost = cost(current_metrics), cost(m)
            if new_cost <= old_cost or rng.random() < math.exp((old_cost - new_cost) / temp):
                current, current_metrics = trial, m
                candidates.add(tuple(current))
                if new_cost < best[0]:
                    best = (new_cost, current[:])
        candidates.add(tuple(best[1]))
        print(f"sweep {sweep + 1}/{SWEEPS}, density weight {weight:g}: "
              f"best mean edge {metrics(best[1])['mean_edge_manhattan_um']:.1f} um")

    evaluated = []
    for assignment in candidates:
        m = metrics(assignment)
        if m is not None:
            evaluated.append({"block_to_region_slot": list(assignment), "metrics": m})
    return evaluated


def main():
    evaluated = search()
    frontier = pareto(evaluated)
    identity = list(range(ROWS * COLS))
    baseline = next(x for x in evaluated if x["block_to_region_slot"] == identity)
    result = {
        "scope": "Geometry-only PE-group-to-fixed-rowflex-region assignment screen; no RTL, GPL placement, routing, timing, or signoff change.",
        "capacity_source": str(LOG),
        "capacity_source_sha256": sha256(LOG),
        "screen_script_sha256": sha256(Path(__file__)),
        "source_mesh_sha256": sha256(RTL),
        "rows": ROWS,
        "cols": COLS,
        "logical_block_kind_by_cell": [
            "logic", "logic", "logic", "timer", "timer", "timer", "crc", "shifter",
            "io", "shifter", "shifter", "io", "timer", "shifter", "timer"
        ],
        "logical_edges": [list(e) for e in EDGES],
        "edge_weights": "uniform across 22 horizontal/vertical logical mesh edges; product workload weights are not frozen",
        "hard_capacity_gate": "1.16 * PE stdcell area / region movable capacity <= 0.85 for every assigned PE",
        "search": {"algorithm": "pair-swap simulated annealing across multiple locality/density scalarizations; report nondominated points", "seed": SEED, "sweeps": SWEEPS, "steps_per_sweep": STEPS, "density_weights": list(LAMBDA_VALUES)},
        "baseline_identity": baseline,
        "feasible_unique_assignments_sampled": len(evaluated),
        "pareto_frontier": frontier,
        "limitations": [
            "Region boxes and their area capacities are held fixed; this tests block-to-box permutation, not arbitrary shape packing.",
            "Region-center Manhattan distance is a proxy, not routed path length or workload-weighted locality.",
            "The sampled Pareto frontier is not a proof of a global optimum.",
            "A promising assignment requires a controlled physical trial and all signoff checks before promotion."
        ],
    }
    path = ROOT / "jigsaw_assignment_screen.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    print(f"wrote {path}")
    print("sampled", len(evaluated), "feasible unique assignments;")
    for i, item in enumerate(frontier[:20]):
        m = item["metrics"]
        print(i, "mean_um", round(m["mean_edge_manhattan_um"], 1),
              "p95_um", round(m["p95_edge_manhattan_um_nearest_rank"], 1),
              "util_cv", round(m["region_utilization_cv"], 4),
              "max_util", round(m["max_region_utilization"], 3),
              "assignment", item["block_to_region_slot"])


if __name__ == "__main__":
    main()
