"""Gate merged Verilator coverage points for the submission RTL only."""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from architecture.sources import FILES

GROUPS = {
    "configuration": "config_block config_latch config_store grid12_loader",
    "host": "project host_interface",
    "pads": "edge_io io_pe",
    "fabric": "temporal_array temporal_grid temporal_soc switch_track_buf fabric_tap",
    "logic": "logic_pe tile_logic",
    "execution": "temporal_pe",
    "integrity": "temporal_fcs",
    "DMA": "temporal_memory stream_reader stream_writer page_rx packet_policy",
    "SRAM": "stream_bank sram_wrapper sram_pin_buf sram_pin_dly sram_pin_ff",
}
KINDS = ("line", "branch", "expr", "toggle")


# Integer percentage floors for the pinned CI simulator, in KINDS order.
# Keep structural constants and parameter branches in the denominator.
FLOORS = {
    "configuration": (75, 100, 97, 59),
    "host": (100, 100, 93, 65),
    "pads": (100, 100, 86, 68),
    "fabric": (100, 75, 82, 52),
    "logic": (100, 100, 80, 75),
    "execution": (100, 100, 82, 73),
    "integrity": (100, 100, 89, 85),
    "DMA": (100, 97, 86, 60),
    "SRAM": (100, 100, 80, 90),
    "Total": (98, 84, 86, 60),
}


def report(path):
    groups = {f"{name}.v": group for group, names in GROUPS.items() for name in names.split()}
    if set(groups) != set(FILES):
        raise SystemExit(f"Review coverage groups — {set(groups) ^ set(FILES)}")
    hits, total = Counter(), Counter()
    seen = set()
    with path.open() as data, path.with_name("misses.tsv").open("w") as misses:
        print("group\tfile\tline\tmetric\tpoint\tscope", file=misses)
        if data.readline().strip() != "# SystemC::Coverage-3":
            raise SystemExit("Unknown Verilator coverage format")
        for row in data:
            key, count = row.rstrip().rsplit("' ", 1)
            fields = dict(item.split("\x02", 1) for item in key.split("\x01")[1:])
            source = Path(fields["f"])
            if source.parent.name != "src":
                continue
            group = groups[source.name]
            seen.add(source.name)
            kind = fields["t"]
            for scope in (group, "Total"):
                total[scope, kind] += 1
                hits[scope, kind] += int(count) > 0
            if not int(count):
                print(group, source.name, fields["l"], kind, fields["o"], fields["h"],
                      sep="\t", file=misses)

    print("\n### Verilator coverage points\n")
    print("| RTL | Line | Branch | Expression | Toggle |\n|---|---:|---:|---:|---:|")
    failures = []
    for group in (*GROUPS, "Total"):
        cells = []
        for kind, floor in zip(KINDS, FLOORS[group], strict=True):
            n, size = hits[group, kind], total[group, kind]
            if not size or 100*n < floor*size:
                failures.append(f"{group} {kind} {n}/{size} below {floor}%")
            cells.append(f"{n}/{size} ({100*n/size:.1f}%)" if size else "—")
        print("|", group, "|", " | ".join(cells), "|")
    if failures:
        raise SystemExit("\n".join(failures))
    if seen != set(FILES):
        raise SystemExit(f"Missing RTL files — {set(FILES)-seen}")


if __name__ == "__main__":
    report(Path(sys.argv[1]))
