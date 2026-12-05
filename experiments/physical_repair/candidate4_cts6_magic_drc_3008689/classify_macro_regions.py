#!/usr/bin/env python3
"""Compare full-chip Magic markers with the two SRAM macro placement boxes."""
from collections import Counter
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
FULL = ROOT / "drc.magic.rpt"
MACRO = ROOT.parent / "sram_macro_magic_drc_3008790" / "drc.magic.rpt"
RECT = re.compile(
    r"^\s*(-?[\d.]+)um\s+(-?[\d.]+)um\s+(-?[\d.]+)um\s+(-?[\d.]+)um$"
)
CELL_NAMES = {"tt_um_protocol_emulator", "RM_IHPSG13_1P_1024x8_c2_bm_bist"}
# DEF placements in microns; macro size comes from its LEF (146.88 x 336.46).
MACROS = ((2.88, 81.0, 149.76, 417.46), (1574.4, 81.0, 1721.28, 417.46))


def parse(path):
    rules = {}
    rule = "(preamble)"
    for line in path.read_text(errors="replace").splitlines():
        match = RECT.match(line)
        if match:
            rules.setdefault(rule, []).append(tuple(map(float, match.groups())))
            continue
        stripped = line.strip()
        if (
            stripped and not stripped.startswith("-")
            and not stripped.startswith("[INFO]")
            and stripped not in CELL_NAMES
        ):
            rule = stripped
    return rules


full = parse(FULL)
macro = parse(MACRO)
print(f"full chip raw boxes: {sum(map(len, full.values()))}")
print(f"one SRAM macro raw boxes: {sum(map(len, macro.values()))}")
by_region = Counter()
outside = []
for boxes in full.values():
    for x1, y1, x2, y2 in boxes:
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        hits = tuple(i for i, (lx, ly, ux, uy) in enumerate(MACROS)
                     if lx - .02 <= cx <= ux + .02 and ly - .02 <= cy <= uy + .02)
        by_region[hits] += 1
        if not hits:
            outside.append((x1, y1, x2, y2))
print(f"marker centers per SRAM macro: {by_region[(0,)]}, {by_region[(1,)]}")
print(f"outside both macro boxes: {len(outside)}")
if outside:
    print("first outside boxes:", outside[:10])
print("full chip / standalone macro raw boxes by rule:")
for rule in sorted(set(full) | set(macro)):
    a, b = len(full.get(rule, ())), len(macro.get(rule, ()))
    print(f"{rule}: full={a} macro={b} two_macros={2*b} delta={a-2*b}")
