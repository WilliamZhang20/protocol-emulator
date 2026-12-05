#!/usr/bin/env python3
"""Voltage-source files for OpenROAD PSM from a Tiny Tapeout tile's DEF.

A tile receives power only through its VPWR/VGND pins: full-height Metal4
stripes that the TT top level feeds at a strap pitch we do not model. Two
bounds bracket any real pitch: sources at both ends of every stripe, and at
the bottom end only (the farthest any cell can be from a feed). Writes
OUT/vsrc_{ends,bottom}_{VPWR,VGND}.loc (x, y, size, voltage; micron).

    tools/sta/ir_sources.py DEF OUT_DIR [VDD]
"""
import re
import sys
from pathlib import Path


def stripes(defn: str, net: str):
    pins = defn[defn.index("\nPINS"):defn.index("END PINS")]
    block = re.search(r"- " + net + r" \+ NET.*?;", pins, re.S).group(0)
    ox, oy = map(int, re.search(r"\+ (?:FIXED|PLACED) \( (-?\d+) (-?\d+) \)", block).groups())
    units = int(re.search(r"UNITS DISTANCE MICRONS (\d+)", defn).group(1))
    for x0, y0, x1, y1 in re.findall(r"LAYER Metal4 \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)", block):
        yield ((int(x0) + int(x1)) / 2 + ox) / units, (int(y0) + oy) / units, (int(y1) + oy) / units, (int(x1) - int(x0)) / units


def main() -> None:
    defn = Path(sys.argv[1]).read_text()
    out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    vdd = float(sys.argv[3]) if len(sys.argv) > 3 else 1.2
    for net, v in (("VPWR", vdd), ("VGND", 0.0)):
        s = list(stripes(defn, net))
        if not s:
            sys.exit(f"no Metal4 pin stripes for {net}")
        ends = [(x, y, w) for x, ya, yb, w in s for y in (ya + w / 2, yb - w / 2)]
        bottom = [(x, ya + w / 2, w) for x, ya, yb, w in s]
        for name, pts in (("ends", ends), ("bottom", bottom)):
            (out / f"vsrc_{name}_{net}.loc").write_text("".join(f"{x:.3f},{y:.3f},{w:.3f},{v}\n" for x, y, w in pts))
        print(f"{net}: {len(s)} stripes")


if __name__ == "__main__":
    main()
