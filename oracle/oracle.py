"""Static fit oracle: protocol requirements x fabric model -> fit matrix,
gap list, and a greedy minimum-addition path.

    python3 oracle/oracle.py [--fabric oracle/fabrics/grid_3x3.json] [--json out.json]

Verdicts per program (necessary conditions only; routing and cycle timing
are NOT checked):
  validated        - the fabric model lists it as running on the real RTL
  fits             - every counted resource, feature and temporal need is met
  count_gap        - only resource counts fall short (a smarter mapping may fit)
  missing          - a feature or temporal capability is absent
Requirements come from the 8x4 programs (an upper bound on resources), so a
count_gap is not proof the protocol cannot be mapped.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
COUNTED = ("timer", "shifter", "coder", "counter", "crc", "edge_cell", "byte_tile")


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def logic_need_eq(req: dict) -> int:
    """Logic need in 2-input-LUT equivalents: a k-input 8x4 cell needs at
    least max(1, k-1) 2-input LUTs (lower bound; only for decomposable
    functions)."""
    return sum(max(1, k - 1) for k in req["parameters"].get("logic_cell_inputs", []))


def logic_have_eq(have: dict) -> int:
    """A 4-input LUT counts as 3 two-input LUTs."""
    return have.get("lut2", 0) + 3 * have.get("lut4", 0)


def gaps(req: dict, fab: dict) -> list[dict]:
    out = []
    r, have = req["resources"], fab["resources"]
    byte_ops = "byte_ops" in fab["temporal"]
    for kind in COUNTED:
        if kind == "byte_tile" and byte_ops:
            continue                                # byte-rate work done by the sequencer
        if r[kind] > have.get(kind, 0):
            out.append({"type": "count", "item": kind, "need": r[kind], "have": have.get(kind, 0)})
    need_lut, have_lut = logic_need_eq(req), logic_have_eq(have)
    if need_lut > have_lut:
        out.append({"type": "count", "item": "logic_lut2_eq", "need": need_lut, "have": have_lut})
    bi = r["bidirectional_pins"]
    need_in = r["input_pins"] + bi * fab["bidirectional_pins_cost"]["input_pins"]
    need_out = r["output_pins"] + bi * fab["bidirectional_pins_cost"]["output_pins"]
    if need_in > have["input_pins"]:
        out.append({"type": "count", "item": "input_pins", "need": need_in, "have": have["input_pins"]})
    if need_out > have["output_pins"]:
        out.append({"type": "count", "item": "output_pins", "need": need_out, "have": have["output_pins"]})
    p, lim = req["parameters"], fab["limits"]
    if p["shifter_width_max"] > lim["shifter_width_max"]:
        out.append({"type": "feature", "item": "shifter_width", "need": p["shifter_width_max"]})
    if p["crc_width_max"] > lim["crc_width_max"]:
        out.append({"type": "feature", "item": "crc_width", "need": p["crc_width_max"]})
    if p["timer_reload_max"] >= 1 << lim["timer_reload_bits"]:
        out.append({"type": "feature", "item": "timer_reload_bits", "need": p["timer_reload_max"]})
    feats = set(fab["features"])
    for f in req["features"]:
        base = f.split(".")[0]
        if f in feats:
            continue
        if f == base and have.get(base, 0) > 0:     # bare tile name, tile present
            continue
        if base in ("coder", "counter", "byte_tile") and f != base:
            continue                                # reported through the tile count
        if f == "byte_tile" and byte_ops:
            continue
        out.append({"type": "feature", "item": f})
    for t in req["temporal_needs"]:
        if t not in fab["temporal"]:
            out.append({"type": "temporal", "item": t})
    return out


def verdict(program: str, g: list[dict], fab: dict) -> str:
    if program in fab.get("validated_on_fabric", {}):
        return "validated"
    if not g:
        return "fits"
    if all(x["type"] == "count" for x in g):
        return "count_gap"
    return "missing"


RANK = {"validated": 0, "fits": 1, "count_gap": 2, "missing": 3}


def evaluate(reqs: dict, targets: dict, fab: dict) -> dict:
    result = {}
    for name, t in targets.items():
        best = None
        for prog in t["alternatives"]:
            g = gaps(reqs[prog], fab)
            v = verdict(prog, g, fab)
            cand = (RANK[v], len(g), prog, v, g)
            if best is None or cand[:2] < best[:2]:
                best = cand
        _, _, prog, v, g = best
        result[name] = {"core": t["core"], "program": prog, "verdict": v, "gaps": g,
                        "partial": fab.get("partial_on_fabric", {}).get(prog)}
    return result


def covered(res: dict) -> set:
    return {n for n, x in res.items() if x["verdict"] in ("validated", "fits")}


def apply(fab: dict, add: dict) -> dict | None:
    if not set(add.get("requires_temporal", [])) <= set(fab["temporal"]):
        return None
    f = copy.deepcopy(fab)
    for k, v in add.get("add", {}).items():
        f["resources"][k] = f["resources"].get(k, 0) + v
        if k in add.get("max", {}) and f["resources"][k] > add["max"][k]:
            return None
    for k, v in add.get("set_min", {}).items():
        if f["resources"].get(k, 0) >= v:
            pass
        f["resources"][k] = max(f["resources"].get(k, 0), v)
    for k, v in add.get("set_limits", {}).items():
        f["limits"][k] = max(f["limits"][k], v)
    new_feats = set(add.get("features", [])) - set(f["features"])
    new_temp = set(add.get("temporal", [])) - set(f["temporal"])
    if not add.get("add") and not new_feats and not new_temp and not any(
            fab["resources"].get(k, 0) < v for k, v in add.get("set_min", {}).items()) and not any(
            fab["limits"][k] < v for k, v in add.get("set_limits", {}).items()):
        return None                                  # no-op
    f["features"] = sorted(set(f["features"]) | new_feats)
    f["temporal"] = sorted(set(f["temporal"]) | new_temp)
    return f


def score(res: dict) -> tuple[int, int, int]:
    cov = covered(res)
    core = sum(1 for n in cov if res[n]["core"])
    open_gaps = 0.0
    for x in res.values():
        if x["verdict"] in ("validated", "fits"):
            continue
        for g in x["gaps"]:
            open_gaps += (g["need"] - g["have"]) / g["need"] if g["type"] == "count" else 1.0
    return core, len(cov), -open_gaps


def greedy(reqs: dict, targets: dict, fab: dict, adds: dict, only_core: bool, steps: int = 40) -> list[dict]:
    """Repeatedly take the addition with the best (core, total, fewer-gaps)
    gain per unit cost. Weighted: a newly covered core target = 3, other = 1,
    each closed gap = 0.1 (count gaps give partial credit)."""
    tg = {n: t for n, t in targets.items() if t["core"] or not only_core}
    path, cost = [], 0.0
    res = evaluate(reqs, tg, fab)
    for _ in range(steps):
        base = score(res)
        if base[1] == len(tg):
            break
        best = None
        for name, add in adds.items():
            f2 = apply(fab, add)
            if f2 is None:
                continue
            r2 = evaluate(reqs, tg, f2)
            s2 = score(r2)
            gain = 3 * (s2[0] - base[0]) + (s2[1] - base[1] - (s2[0] - base[0])) + 0.1 * (s2[2] - base[2])
            if gain <= 0:
                continue
            ratio = gain / add["cost"]
            if best is None or ratio > best[0]:
                best = (ratio, name, f2, r2)
        if best is None:
            break
        _, name, fab, res = best
        cost += adds[name]["cost"]
        cov = covered(res)
        path.append({"add": name, "cumulative_cost_k_um2": round(cost, 1),
                     "core_covered": sorted(n for n in cov if res[n]["core"]),
                     "covered": len(cov), "of": len(tg)})
    return path, fab, res


def minimum_fabric(reqs: dict, targets: dict) -> dict:
    """Per resource: the largest need over targets, taking for each target
    the alternative that needs the least of that resource."""
    keys = list(next(iter(reqs.values()))["resources"].keys())
    out = {}
    for k in keys:
        worst, who = 0, None
        for name, t in targets.items():
            need = min(reqs[p]["resources"][k] for p in t["alternatives"])
            if need > worst:
                worst, who = need, name
        out[k] = {"max_need": worst, "driven_by": who}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fabric", default=str(HERE / "fabrics/grid_3x3.json"))
    ap.add_argument("--json", default=str(HERE / "reports/oracle_grid_3x3.json"))
    args = ap.parse_args()
    fab = load(Path(args.fabric))
    targets = load(HERE / "targets.json")["targets"]
    adds = load(HERE / "additions.json")["additions"]
    reqs = {p.stem: load(p) for p in (HERE / "requirements").glob("*.json")}

    res = evaluate(reqs, targets, fab)
    core_path, core_fab, _ = greedy(reqs, targets, fab, adds, only_core=True)
    all_path, all_fab, all_res = greedy(reqs, targets, fab, adds, only_core=False)
    report = {"fabric": fab["name"], "targets": res,
              "minimum_fabric_8x4_mapping": minimum_fabric(reqs, targets),
              "greedy_core": core_path, "greedy_all": all_path,
              "greedy_all_uncovered": {n: x["gaps"] for n, x in all_res.items()
                                       if x["verdict"] not in ("validated", "fits")},
              "greedy_all_final_fabric": all_fab}
    Path(args.json).parent.mkdir(exist_ok=True)
    Path(args.json).write_text(json.dumps(report, indent=1) + "\n")

    print(f"Fabric: {fab['name']}\n")
    print(f"{'target':20s} {'core':4s} {'verdict':10s} {'program':28s} gaps")
    for n, x in res.items():
        g = ", ".join(f"{y['item']}" + (f" {y['have']}->{y['need']}" if y["type"] == "count" else "")
                      for y in x["gaps"])
        note = f"  [partial: {x['partial']}]" if x["partial"] else ""
        print(f"{n:20s} {'*' if x['core'] else '':4s} {x['verdict']:10s} {x['program']:28s} {g}{note}")
    cov = covered(res)
    print(f"\nCovered: {len(cov)}/{len(res)} (core {sum(1 for n in cov if res[n]['core'])}/"
          f"{sum(1 for x in res.values() if x['core'])})")
    for title, path in (("core targets", core_path), ("all targets", all_path)):
        print(f"\nGreedy additions ({title}):")
        for s in path:
            print(f"  +{s['add']:17s} cum {s['cumulative_cost_k_um2']:6.1f}k  covered {s['covered']}/{s['of']}")
    if report["greedy_all_uncovered"]:
        print("\nStill uncovered after greedy (all):")
        for n, g in report["greedy_all_uncovered"].items():
            print(f"  {n}: {', '.join(y['item'] for y in g)}")
    print(f"\nWrote {args.json}")


if __name__ == "__main__":
    main()
