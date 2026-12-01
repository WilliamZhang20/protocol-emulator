#!/usr/bin/env python3
"""Placements for the kept cells at the SRAM pins (src/program_memory.v
PIN_REG): one flop per SRAM input, one buffer per A_DOUT bit and one for
A_CLK, each in the
rows directly below its macro pin (every signal pin is on the macro's bottom
edge), so the nets on the macro's pins are a few microns long by
construction.

    tools/sram_pin_placement.py          print the MANUAL_GLOBAL_PLACEMENTS JSON
    tools/sram_pin_placement.py --write  write it into src/config.json

test/check_gds_config.py requires config.json to equal this output.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "src" / "config.json"
LEF = ROOT / "macro" / "RM_IHPSG13_1P_1024x8_c2_bm_bist" / "RM_IHPSG13_1P_1024x8_c2_bm_bist.lef"

# The two stream-bank macros (config.json MACROS, R0) and their wrappers.
BANKS = {
    "fabric.memory.row2_col0.bank.macro_bank.memory": (2.88, 81.0),
    "fabric.memory.row2_col2.bank.macro_bank.memory": (1574.4, 81.0),
}
# Core rows (13-openroad-floorplan: core from y 3.78, rows 3.78 high on a
# 0.48 site grid from x 2.88); row n starts at 3.78 * (n + 1), even rows N.
ROW_H, SITE_W, CORE_X0, CORE_Y0 = 3.78, 0.48, 2.88, 3.78
CELL_W = {"ff": 12.96, "buf": 3.84}  # sg13cmos5l_dfrbpq_1, sg13cmos5l_buf_4

# program_memory: pin.in[k] registers d[k], d = {men, wen, ren, addr[9:0],
# din[7:0]}; pin.out[k] buffers A_DOUT[k].
FLOP_PINS = [f"A_DIN[{k}]" for k in range(8)] + [f"A_ADDR[{k}]" for k in range(10)] + ["A_REN", "A_WEN", "A_MEN"]


def pin_x() -> dict[str, float]:
    """Centre x of every bottom-edge signal pin, relative to the macro."""
    text = LEF.read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"PIN (\S+)(.*?)END \1", text, re.S):
        r = re.search(r"RECT\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*;", m.group(2))
        if r and float(r.group(2)) == 0.0:
            out[m.group(1)] = (float(r.group(1)) + float(r.group(3))) / 2
    return out


def snap(x: float) -> float:
    return round(CORE_X0 + round((x - CORE_X0) / SITE_W) * SITE_W, 2)


def placements() -> dict[str, dict]:
    px = pin_x()
    cells = [(f"pin.in[{k}].ff.sram_pin_cell", "ff", px[p]) for k, p in enumerate(FLOP_PINS)]
    cells += [(f"pin.out[{k}].buf_.sram_pin_cell", "buf", px[f"A_DOUT[{k}]"]) for k in range(8)]
    cells += [("pin.ck.sram_pin_cell", "buf", px["A_CLK"])]   # the macro's clock buffer
    cells.sort(key=lambda c: c[2])
    result = {}
    for prefix, (mx, my) in BANKS.items():
        top = int((my - CORE_Y0) // ROW_H) - 1      # the highest row wholly below the macro
        used: dict[int, list[tuple[float, float]]] = {}   # row -> occupied [x0, x1)
        for name, kind, x in cells:
            w = CELL_W[kind]
            want = snap(mx + x - w / 2)
            best = None
            for row in range(top, top - 6, -1):
                spans = used.get(row, [])
                # the wanted slot, or flush against either side of a placed cell
                for left in [want] + [snap(b) for _, b in spans] + [snap(a - w) for a, _ in spans]:
                    if all(left + w <= a or left >= b for a, b in spans):
                        cost = abs(left - want) + (top - row) * ROW_H
                        if best is None or cost < best[0]:
                            best = (cost, row, left)
            _, row, left = best
            used.setdefault(row, []).append((left, left + w))
            result[f"{prefix}.{name}"] = {
                "location": [left, round(CORE_Y0 + row * ROW_H, 2)],
                "orientation": "N" if row % 2 == 0 else "FS",
            }
    return dict(sorted(result.items()))


def main() -> None:
    data = placements()
    if "--write" in sys.argv:
        text = CONFIG.read_text(encoding="utf-8")
        block = json.dumps(data, indent=2).replace("\n", "\n  ")
        new, n = re.subn(r'"MANUAL_GLOBAL_PLACEMENTS": \{.*?\n  \}', f'"MANUAL_GLOBAL_PLACEMENTS": {block}', text, flags=re.S)
        if n != 1:
            sys.exit("config.json has no MANUAL_GLOBAL_PLACEMENTS block to replace")
        CONFIG.write_text(new, encoding="utf-8")
    else:
        print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
