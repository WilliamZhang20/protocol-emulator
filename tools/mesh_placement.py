"""Report PE and switch configuration latch locations in an OpenROAD DEF."""

import argparse
import re
from collections import defaultdict
from pathlib import Path
from statistics import median

# These hierarchical latch names survive flattening in both GRID12 netlists.
INSTANCE = re.compile(
    r"^\s*- fabric\.(?:array\.)?(cell_block\[|grid\.site\[|route_cfg_|integrity\[)(\d+)"
    r".*? sg13cmos5l_dl\w+ \+ (?:PLACED|FIXED) \( (\d+) (\d+) \)"
)


def report(path):
    groups = defaultdict(list)
    islands = defaultdict(list)
    units = None
    with path.open() as src:
        for line in src:
            if line.startswith("UNITS DISTANCE MICRONS"):
                units = int(line.split()[3])
            if line.startswith("END COMPONENTS"):
                break
            match = INSTANCE.match(line.replace("\\", ""))
            if match:
                kind, site, x, y = match.groups()
                points = (
                    islands[int(site)]
                    if kind == "integrity["
                    else groups[int(site), kind == "cell_block["]
                )
                points.append((int(x), int(y)))
    if not units:
        raise ValueError(f"{path} has no DEF distance units")

    def center(site, pe):
        points = groups[site, pe]
        if not points:
            raise ValueError(f"Missing {'PE' if pe else 'switch'} latches at site {site}")
        return tuple(median(axis) / units for axis in zip(*points))

    print(path)
    print("Site    PE x    PE y    SW x    SW y   Manhattan distance (um)")
    gaps = []
    for site in range(12):
        pe, switch = center(site, True), center(site, False)
        gap = sum(abs(a - b) for a, b in zip(pe, switch))
        gaps.append(gap)
        print(f"{site:4}" + "".join(f"{v:8.1f}" for v in (*pe, *switch, gap)))
    print(f"Median {median(gaps):.1f} um, maximum {max(gaps):.1f} um")

    # Use all placed configuration latches, including those that were never
    # anchored. A correct seed count cannot detect subsequent drift.
    for pe, label in [(True, "PE"), (False, "Switch")]:
        xy = [center(i, pe) for i in range(12)]
        rows = [xy[i:i+4] for i in range(0, 12, 4)]
        cols = [xy[i::4] for i in range(4)]
        row_skew = [max(y for _,y in row)-min(y for _,y in row) for row in rows]
        col_skew = [max(x for x,_ in col)-min(x for x,_ in col) for col in cols]
        ordered = sum(a[0] < b[0] for row in rows for a,b in zip(row,row[1:]))
        ordered += sum(a[1] > b[1] for col in cols for a,b in zip(col,col[1:]))
        print(f"{label} centers: {ordered}/17 neighbors in order, "
              f"worst row skew {max(row_skew):.1f} um, worst column skew {max(col_skew):.1f} um")

    switches = [center(i, False) for i in range(12)]
    for site in range(12):
        points = groups[site, True]
        local = 0
        for x,y in points:
            distances = [abs(x/units-sx) + abs(y/units-sy) for sx,sy in switches]
            local += distances[site] == min(distances)
        print(f"PE {site}: {local}/{len(points)} latches nearest own switch ({local/len(points):.1%})")

    for i, points in sorted(islands.items()):
        x, y = (median(axis) / units for axis in zip(*points))
        print(
            f"Island {i} has {len(points)} configuration latches centered at ({x:.1f}, {y:.1f}) um"
        )
        for site in (4 + 3 * i, 8 + 3 * i):
            sx, sy = center(site, False)
            print(f"  S{site} separation {abs(x - sx) + abs(y - sy):.1f} um")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("defs", type=Path, nargs="+")
    for path in parser.parse_args().defs:
        report(path)
