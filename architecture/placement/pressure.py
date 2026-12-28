"""Summarize OpenROAD detailed-route reports by layer, net and physical area."""

import argparse
from collections import Counter
from pathlib import Path
import re


BOX = re.compile(r"bbox = \(([^,]+), ([^)]+)\) - \(([^,]+), ([^)]+)\) on Layer (\S+)")


def markers(path):
    with path.open() as stream:
        lines = (line.strip() for line in stream if line.strip())
        for line in lines:
            sources = next(lines, "")
            match = BOX.fullmatch(next(lines, ""))
            if not line.startswith("violation type: ") or not sources.startswith("srcs: ") or not match:
                raise ValueError(f"{path} contains an incomplete or malformed marker at {line!r}")
            x0, y0, x1, y1 = map(float, match.groups()[:4])
            yield (match[5], line.split(": ", 1)[1], tuple(sorted(sources.split()[1:])),
                   (x0 + x1) / 2, (y0 + y1) / 2)


def summarize(path, size, previous):
    layers, tiles, nets, current = Counter(), Counter(), Counter(), Counter()
    for layer, rule, sources, x, y in markers(path):
        layers[layer] += 1
        tiles[int(x // size) * size, int(y // size) * size] += 1
        nets.update(set(sources))
        current[layer, rule, sources, x, y] += 1
    print(path, sum(layers.values()), "markers", dict(layers))
    if previous is not None:
        print("  Unchanged markers from previous report", sum((previous & current).values()))
    print(f"  Top {size} µm bins by lower-left coordinate", tiles.most_common(5))
    print("  Most frequent sources", nets.most_common(5))
    return current


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path, help="Raw .drc files in iteration order")
    parser.add_argument("--size", type=int, default=50, help="Bin width in microns")
    args = parser.parse_args()
    if args.size <= 0:
        parser.error("--size must be positive")
    previous = None
    for report in args.reports:
        previous = summarize(report, args.size, previous)
