#!/usr/bin/env python3
"""Weight placed PE centroid distances by links in compiled 3x5 images.

The compiler's OverlapSim independently decodes the checked-in generated
bitstreams. This avoids rerunning source lowering, which needs the unavailable
CIRCT frontend shared library. The output is configured-link locality, not
activity-weighted traffic, routed wire length, timing, or signoff.
"""
import hashlib
import json
import math
import subprocess
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
COMPILER = REPO.parent / "protocol-emulator-compiler"
BACKEND = COMPILER / "backend"
COMPILED = REPO / "experiments/grid_fabric/reorg/compiled"
SCREEN = COMPILER / "experiments/arch_study/product_screen_v0.json"
TARGET = "mesh_3x5_sh4tc5_win"


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def decode_edges(sim):
    edges = Counter()
    links = []
    for sink_cell in range(sim.n):
        for sink in range(sim.nsinks(sink_cell)):
            source = sim.sink(sink_cell, sink)
            if source[0] != "opin" or source[1] == sink_cell:
                continue
            item = {"source_cell": source[1], "source_local": source[2],
                    "sink_cell": sink_cell, "sink_index": sink}
            links.append(item)
            edges[(source[1], sink_cell)] += 1
    return edges, links


def describe(name, edges, coords):
    weighted_euclidean = []
    weighted_manhattan = []
    for (a, b), count in sorted(edges.items()):
        if a not in coords or b not in coords:
            continue
        ca, cb = coords[a], coords[b]
        euclidean = math.dist(ca, cb)
        manhattan = abs(ca[0] - cb[0]) + abs(ca[1] - cb[1])
        weighted_euclidean.extend([euclidean] * count)
        weighted_manhattan.extend([manhattan] * count)
    return {
        "workload": name,
        "programmed_inter_pe_sink_links": sum(edges.values()),
        "unique_directed_cell_pairs": len(edges),
        "mean_euclidean_centroid_distance_um":
            sum(weighted_euclidean) / len(weighted_euclidean) if weighted_euclidean else None,
        "mean_manhattan_centroid_distance_um":
            sum(weighted_manhattan) / len(weighted_manhattan) if weighted_manhattan else None,
    }


def summarize(workloads):
    valid = [x for x in workloads if x["mean_euclidean_centroid_distance_um"] is not None]
    total_links = sum(x["programmed_inter_pe_sink_links"] for x in valid)
    return {
        "workloads_with_inter_pe_links": len(valid),
        "programmed_inter_pe_sink_links": total_links,
        "link_weighted_mean_euclidean_centroid_distance_um":
            sum(x["mean_euclidean_centroid_distance_um"] *
                x["programmed_inter_pe_sink_links"] for x in valid) / total_links
            if total_links else None,
        "equal_workload_mean_euclidean_centroid_distance_um":
            sum(x["mean_euclidean_centroid_distance_um"] for x in valid) / len(valid)
            if valid else None,
        "link_weighted_mean_manhattan_centroid_distance_um":
            sum(x["mean_manhattan_centroid_distance_um"] *
                x["programmed_inter_pe_sink_links"] for x in valid) / total_links
            if total_links else None,
        "equal_workload_mean_manhattan_centroid_distance_um":
            sum(x["mean_manhattan_centroid_distance_um"] for x in valid) / len(valid)
            if valid else None,
    }


def rtl_kind_map(path):
    text = path.read_text(errors="replace")
    constants = {name: int(value) for name, value in re.findall(
        r"\b(IO|TIMER|SHIFTER|CRC|LOGIC)\s*=\s*(\d+)", text)}
    function = re.search(r"(?ms)function integer kind\(input integer c\);(.*?)endfunction", text)
    if not function or len(constants) != 5:
        raise ValueError(f"cannot parse tile-kind function from {path}")
    code_kind = {value: name.lower() for name, value in constants.items()}
    mapping = {}
    for cells, kind in re.findall(r"(?m)^\s*([\d, ]+):\s*kind\s*=\s*(IO|TIMER|SHIFTER|CRC|LOGIC)\s*;", function.group(1)):
        for cell in (int(x.strip()) for x in cells.split(",")):
            mapping[cell] = kind.lower()
    default = re.search(r"default:\s*kind\s*=\s*(IO|TIMER|SHIFTER|CRC|LOGIC)", function.group(1))
    if default:
        for cell in range(15):
            mapping.setdefault(cell, default.group(1).lower())
    if sorted(mapping) != list(range(15)):
        raise ValueError(f"incomplete kind map from {path}: {mapping}")
    return mapping


def main():
    import sys
    sys.path.insert(0, str(BACKEND))
    from hardware.architecture import verilog_params
    from hardware.overlap import OverlapSim
    from hardware.targets import logic_meshes

    contract = next(c for c in logic_meshes() if c["name"] == TARGET)
    screen = json.loads(SCREEN.read_text())
    names = screen["single_programs"]
    missing = []
    inputs = {}
    current = json.loads((HERE / "placed_islands_dpl.json").read_text())
    p10 = json.loads((HERE / "p10_placed_islands_dpl.json").read_text())
    current_rtl = Path(current["def_path"]).parents[3] / "mesh.v"
    p10_rtl = Path(p10["def_path"]).parents[3] / "mesh.v"
    expected_kind_map = {i: cell["kind"] for i, cell in enumerate(contract["cells"])}
    kind_maps = {"current": rtl_kind_map(current_rtl), "p10": rtl_kind_map(p10_rtl)}
    if any(mapping != expected_kind_map for mapping in kind_maps.values()):
        raise ValueError("physical current/P10 cell-kind maps differ from the compiled 3x5 contract")
    candidates = {
        "current_gpl_region_guidance": current,
        "p10_unconstrained_control": p10,
    }
    result_rows = {key: [] for key in candidates}
    link_records = {}

    for name in names:
        stem = f"{name}.{TARGET}"
        hex_path = COMPILED / f"{stem}.hex"
        mesh_path = COMPILED / f"{stem}.mesh.json"
        if not hex_path.is_file() or not mesh_path.is_file():
            missing.append(name)
            continue
        params = json.loads(mesh_path.read_text())["params"]
        if params != verilog_params(contract):
            raise ValueError(f"{name}: compiled image parameters do not match {TARGET}")
        words = [int(line, 16) for line in hex_path.read_text().split()]
        bits = sum(word << (32 * i) for i, word in enumerate(words))
        sim = OverlapSim(contract, bits)
        edges, links = decode_edges(sim)
        link_records[name] = links
        inputs[name] = {"hex_sha256": sha(hex_path), "mesh_sha256": sha(mesh_path),
                        "word_count": len(words), "link_count": len(links)}
        for key, placed in candidates.items():
            coords = {x["cell"]: x["centroid_um"] for x in placed["cells"]
                      if x["centroid_um"] is not None}
            row = describe(name, edges, coords)
            row["per_workload_links"] = links
            result_rows[key].append(row)

    output = {
        "scope": "Configured PE-to-PE sink-link weighted DPL centroid distances for compiled named standalone images. Equal workload weights are exploratory only; bitstream link counts are not run-time activity. Not routed wire, timing, or signoff.",
        "analysis_script_sha256": sha(Path(__file__).resolve()),
        "target": TARGET,
        "product_screen_label": screen["label"],
        "product_screen_sha256": sha(SCREEN),
        "compiler_git_head": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=COMPILER, text=True).strip(),
        "compiler_worktree_dirty": bool(subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=COMPILER, text=True).strip()),
        "decoder_sources": {str(p.relative_to(COMPILER)): sha(p) for p in (
            BACKEND / "hardware/architecture.py", BACKEND / "hardware/overlap.py",
            BACKEND / "hardware/targets.py")},
        "placement_sources": {
            "current": {"data_sha256": sha(HERE / "placed_islands_dpl.json"),
                        "def_sha256": current["def_sha256"],
                        "rtl_sha256": sha(current_rtl)},
            "p10": {"data_sha256": sha(HERE / "p10_placed_islands_dpl.json"),
                    "def_sha256": p10["def_sha256"],
                    "rtl_sha256": sha(p10_rtl)},
            "verified_cell_kind_map": [expected_kind_map[i] for i in range(15)]},
        "compiled_program_count": len(inputs),
        "expected_standalone_program_count": len(names),
        "missing_programs": missing,
        "concurrency_cases_not_in_compiled_directory": screen["concurrent_cases"],
        "compiled_input_hashes": inputs,
        "candidates": {
            key: {"summary": summarize(rows), "workloads": rows}
            for key, rows in result_rows.items()},
        "limitations": [
            "The compiler frontend library was unavailable, so the script decodes archived bitstreams without rerunning source lowering or placement.",
            "Only inter-PE sink links are counted; SRAM/host/pad interfaces and route-track occupancy are not included.",
            "Every statically configured link is weighted equally within a workload; no execution trace or link activity profile exists.",
            "P10 and current RTL cell-kind maps are parsed and required to match the compiled contract before comparing logical cell indices.",
            "DPL centroid distance is a placement lower-bound proxy, not routed path length, timing, or signoff."
        ]
    }
    out = HERE / "workload_weighted_pe_locality.json"
    out.write_text(json.dumps(output, indent=2) + "\n")
    print(out)
    for key, candidate in output["candidates"].items():
        print(key, json.dumps(candidate["summary"], sort_keys=True))
    print("compiled", len(inputs), "of", len(names), "missing", missing)


if __name__ == "__main__":
    main()
