"""Measure GRID12 state, configuration and switch locations in OpenROAD DEF."""

import argparse
import re
from collections import defaultdict
from pathlib import Path
from statistics import median

if __package__:
    from .refill_wires import placement
else:
    from refill_wires import placement

# These hierarchical latch names survive flattening in both GRID12 netlists.
INSTANCE = re.compile(
    r"^\s*- fabric\.(?:array\.)?(cell_block\[|grid\.site\[|route_cfg_|integrity\[)(\d+)"
    r".*? sg13cmos5l_dl\w+ \+ (?:PLACED|FIXED) \( (\d+) (\d+) \)"
)


# State flops are anonymous after flattening. Only a named Q net establishes
# ownership. Exclude shared configuration aliases and host parameter inputs.
STATE = re.compile(
    r"^fabric\.(?:array\.cell_block\[(\d+)\]\.(?:programmable|paired)\.tile\."
    r"|integrity\[(\d+)\]\.|edge_units\.)"
)
FLOP = re.compile(r"^\s*- (\S+) sg13cmos5l_df\w+ .*?\+ (?:PLACED|FIXED) \( (\d+) (\d+) \)")


def datapaths(path, *, instances=False, links=False):
    flops, state = {}, defaultdict(list)
    group = None
    with path.open() as src:
        for raw in src:
            line = raw.replace("\\", "")
            if line.startswith("END NETS"):
                break
            if match := FLOP.match(line):
                flops[match[1]] = match[1] if instances else (int(match[2]), int(match[3]))
            if line.lstrip().startswith("- "):
                group = None
                net = line.split(maxsplit=2)[1]
                if links:
                    group = placement(net)
                m = STATE.match(net)
                if m and not any(x in net for x in (".latch.", ".param_data", ".core.hdata", ".core.hmask")):
                    group = int(m[1]) if m[1] else ("CRC"+m[2] if m[2] else "IO")
            if group is not None:
                for inst in re.findall(r"\( (\S+) Q \)", line):
                    if inst in flops:
                        state[group].append(flops[inst])
            if ";" in line:
                group = None
    return state


def midpoint(points, units):
    return tuple(median(axis) / units for axis in zip(*points))


def distance(a, b):
    return sum(abs(x-y) for x, y in zip(a, b))


def report(path, check=False, svg=None):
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


    state = datapaths(path, links=True)
    if not state:
        if check or svg:
            raise ValueError("no named state nets")
        return
    centers = {}
    local = total = 0
    errors = []
    for site in [*range(12), "CRC0", "CRC1", "IO"]:
        points = state[site]
        if not points:
            raise ValueError(f"missing state flops for {site}")
        centers[site] = xy = midpoint(points, units)
        x, y = xy
        note = ""
        if isinstance(site, int):
            gap = distance(xy, switches[site])
            nearby = sum(distance((a/units,b/units), switches[site]) ==
                         min(distance((a/units,b/units), sw) for sw in switches)
                         for a,b in points)
            total += len(points)
            local += nearby
            note = f", own switch {gap:.1f} um, {nearby}/{len(points)} locally placed"
            for kind, pt in (("state", xy), ("configuration", center(site, True))):
                if distance(pt, switches[site]) > min(distance(pt, s) for s in switches):
                    errors.append(f"PE {site} {kind} closer to a different switch")
        elif site == "IO":
            if x >= 770 or y < 620:
                errors.append("I/O outside upper left")
        elif not (12 <= y <= 395 and (156 <= x <= 244 if site == "CRC0" else 1480 <= x <= 1568)):
            errors.append(f"{site} outside its island")
        print(f"State {site}: {len(points)} flops at ({x:.1f}, {y:.1f}) um{note}")
    for kind, pts in (("state", centers), ("switch", switches),
                      ("configuration", [center(i, True) for i in range(12)])):
        if any((i%4 and pts[i][0] <= pts[i-1][0]) or
               (i>=4 and pts[i][1] >= pts[i-4][1]) for i in range(12)):
            errors.append(f"{kind} grid order violated")
    row_skew = max(max(row) - min(row) for row in
                   ([centers[i][1] for i in range(r,r+4)] for r in (0,4,8)))
    col_skew = max(max(col) - min(col) for col in
                   ([centers[i][0] for i in range(c,12,4)] for c in range(4)))
    print(f"State flops nearest own switch: {local}/{total} ({local/total:.1%})")
    print(f"State skew: row {row_skew:.1f} um, column {col_skew:.1f} um")
    if row_skew > 83 or col_skew > 174:
        errors.append("state centers drift by more than half a grid slot")
    links = {key: midpoint(state.pop(key), units) for key in list(state) if isinstance(key, tuple)}
    if svg:
        draw(svg, centers, switches, groups, state, units, links)
    if errors:
        print("Placement warnings:", ", ".join(errors))
        if check:
            raise ValueError("misplaced grid components")


def draw(path, centers, switches, groups, state, units, links):
    """Plot measured positions, including the cells outside their intended slots."""
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1824 935" font-family="sans-serif">',
           '<rect width="1824" height="935" fill="#f5f8fb"/>',
           '<text x="50" y="58" font-size="34" font-weight="bold" fill="#12334a">GRID12   /   Detailed placement</text>',
           '<text x="50" y="97" font-size="23" fill="#34536a">Configuration in grey · State in teal · Switches in orange · Refill stages in purple · Dashed lines join PE and switch</text>',
           '<g transform="translate(50 130)">',
           '<rect width="1724" height="711" fill="white" stroke="#9aabbc"/>']
    for x in (2.88,1574.4):
        out.append(f'<rect x="{x}" y="293" width="146.88" height="336.46" fill="#dce4ed"/>')
        out.append(f'<text x="{x+73}" y="466" text-anchor="middle" font-size="24" fill="#40576f">SRAM</text>')
    for i, (x,y) in enumerate(switches):
        a,b = centers[i]
        out.append(f'<path d="M{x:.1f} {711-y:.1f} L{a:.1f} {711-b:.1f}" stroke="#486477" stroke-width="3" stroke-dasharray="6 4"/>')
    for collection, color, r in (([groups[i,True] for i in range(12)],"#b1bfcc",2),
                                  (state.values(),"#008c87",3)):
        out.append(f'<g fill="{color}" opacity="0.72">')
        for pts in collection:
            out.extend(f'<circle cx="{x/units:.1f}" cy="{711-y/units:.1f}" r="{r}"/>' for x,y in pts)
        out.append('</g>')
    for i, (x,y) in enumerate(switches):
        out.append(f'<rect x="{x-10:.1f}" y="{701-y:.1f}" width="20" height="20" fill="#e47b1b"/>')
    for (bank, row), (x, y) in links.items():
        out.append(f'<circle cx="{x:.1f}" cy="{711-y:.1f}" r="9" fill="#793ca6" stroke="white" stroke-width="2"/>')
        if row == -1:
            out.append(f'<text x="{x+15:.1f}" y="{718-y:.1f}" font-size="21" fill="#612987">Cursor {bank}</text>')
    for site,(x,y) in centers.items():
        name = "LTLTSLTSSTLS"[site]+str(site) if isinstance(site,int) else site
        out.append(f'<text x="{x:.1f}" y="{718-y:.1f}" font-size="23" font-weight="bold" text-anchor="middle" fill="#06354a" stroke="white" stroke-width="6" paint-order="stroke">{name}</text>')
    out.append('</g><text x="50" y="895" font-size="22" fill="#34536a">1,724 × 711 µm · Labels mark median register locations. Combinational cells and routing omitted.</text></svg>')
    path.write_text("\n".join(out)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("defs", type=Path, nargs="+")
    parser.add_argument("--check", action="store_true", help="require ordered centers and local ownership")
    parser.add_argument("--svg", type=Path, help="plot state and latch positions for a single DEF")
    args = parser.parse_args()
    if args.svg and len(args.defs) != 1:
        parser.error("--svg requires a single DEF")
    for path in args.defs:
        report(path, args.check, args.svg)
