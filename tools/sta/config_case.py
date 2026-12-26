#!/usr/bin/env python3
"""Configuration-aware static timing: the Tcl that turns the chip's netlist
into the circuit one compiled program forms.

A generic run (src/mesh_chip.sdc) times every path any configuration could
form. Chips with combinational actors (ACTOR=1) disabled the actor_cut_buf
A -> X arcs there, so routes through an actor were not timed at all; this
re-enables them (a no-op on ACTOR=2 chips, whose actor outputs are flops). With a program's image
fixed on the configuration latches (set_case_analysis on each latch's Q:
byte b of the vector is store.by[b], bit k is .s.bit_[k]), OpenSTA
propagates the constants through every track and sink selector, so only
the paths the program forms remain, and the actor arcs can be timed.

    tools/sta/config_case.py NETLIST STEM OUT.tcl

STEM is a compiled program without extension (its STEM.hex is the vector,
32-bit words, word i = bits [32i, 32i+32)). Not covered, so still timed for
every value (conservative): the PE-held shifter/CRC tile words (written over
the parameter port into flops, mesh_soc PE_HELD) and every tile register
the mesh loads from the store (case analysis stops at a flop).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# Configuration latch instance names -> vector bit. One store holding every
# byte (A3 chips), or candidate 4's latches held in the tiles: cell c's byte b
# is vector bits [512c + 8b, +8) (cell_config.v), the top block from vector
# bit 7680 (config_store.v).
LAYOUTS = [
    (re.compile(r"\\(store\.by\[(\d+)\]\.s\.bit_\[(\d+)\]\.in_range\.l\.q\.u) "),
     lambda b, k: 8 * int(b) + int(k)),
    (re.compile(r"\\(\S*cells\[(\d+)\]\.\w+\.tile\.config_\.byte_q\[(\d+)\]\.stored\.bit_\[(\d+)\]\.latch_\.latch\.u) "),
     lambda c, b, k: 512 * int(c) + 8 * int(b) + int(k)),
    (re.compile(r"\\(store\.byte_\[(\d+)\]\.bit_\[(\d+)\]\.stored\.latch\.u) "),
     lambda b, k: 7680 + 8 * int(b) + int(k)),
    # Word endpoint retains the gate and alias addresses of logical slot 6.
    (re.compile(r"\\(\S*word_port\.(gate|alias)_config\.byte_q\[(\d+)\]\.stored\.bit_\[(\d+)\]\.latch_\.latch\.u) "),
     lambda name, b, k: 8 * ((411 if name == "gate" else 443) + int(b)) + int(k)),
    # switch grid: switch g's selectors at the switch (mesh.v config_block),
    # bytes 1026 + 10g
    (re.compile(r"\\(\S*switch_\[(\d+)\]\.cfg\.byte_q\[(\d+)\]\.stored\.bit_\[(\d+)\]\.latch_\.latch\.u) "),
     lambda g, b, k: 7680 + 528 + 80 * int(g) + 8 * int(b) + int(k)),
    # switch grid, config bus step 3: the word network's bytes 960.. and the
    # edge io units' bytes 996.., each held beside its logic (mesh.v)
    (re.compile(r"\\(\S*word_cfg\.byte_q\[(\d+)\]\.stored\.bit_\[(\d+)\]\.latch_\.latch\.u) "),
     lambda b, k: 7680 + 8 * int(b) + int(k)),
    (re.compile(r"\\(\S*edge_cfg\.byte_q\[(\d+)\]\.stored\.bit_\[(\d+)\]\.latch_\.latch\.u) "),
     lambda b, k: 7680 + 288 + 8 * int(b) + int(k)),
]


def find_latches(text: str) -> dict[str, int]:
    """Latch instance name -> the vector bit it holds."""
    # GRID15 stores complete bundles only, aligned to bytes per switch.
    grid15 = bool(re.search(r"switch_\[(?:[89]|1[0-4])\]\.cfg\.byte_q", text))
    starts = (0, 4, 9, 14, 19, 23, 29, 36, 43, 50, 56, 60, 65, 70, 75)
    found = {}
    for pattern, bit in LAYOUTS:
        for m in pattern.finditer(text):
            if grid15 and 'switch_[' in m.group(1):
                g, b, k = map(int, m.groups()[1:])
                found[m.group(1)] = 8208 + 8*(starts[g]+b) + k
            else:
                found[m.group(1)] = bit(*m.groups()[1:])
    if 'aux_param_cfg.byte_q' in text:
        # Five-shifter dual CRC mesh. Connection blocks use the logical
        # owner's slot, while the switch selectors use physical indices.
        owners = (0, 1, 5, 4, 10, 8, 2, 3, 9, 13, 6, 7, 12, 11, 14)
        bases = {'aux_inputs_cfg': 260, 'aux_param_cfg': 264,
                 'page_cfg': 329, 'split_config': 330,
                 'cb_config': 200, 'packet_cfg': 1105, 'word_port.gate_config': 392}
        extra = re.compile(
            r"\\(\S*?(aux_inputs_cfg|aux_param_cfg|page_cfg|split_config|cb_config|packet_cfg|word_port\.gate_config|"
            r"cells\[(\d+)\]\.shifter\.return_cfg|switch_\[(\d+)\]\.cb\.config_)"
            r"\.byte_q\[(\d+)\]\.stored\.bit_\[(\d+)\]\.latch_\.latch\.u) ")
        for name, block, cell, switch, byte, bit in extra.findall(text):
            if cell:
                base = 64 * int(cell) + 4
            elif switch:
                base = 64 * owners[int(switch)]
            else:
                base = bases[block]
            found[name] = 8 * (base + int(byte)) + int(bit)
    return found


def tcl_name(name: str) -> str:
    return name.replace("[", "\\[").replace("]", "\\]")


def main() -> None:
    netlist, stem, out = sys.argv[1:4]
    words = [int(x, 16) for x in Path(stem + ".hex").read_text().split()]
    vector = sum(w << (32 * i) for i, w in enumerate(words))
    latches = find_latches(Path(netlist).read_text())
    if not latches:
        sys.exit(f"no configuration latches found in {netlist}")
    ones = 0
    lines = [f"# {Path(stem).name}: {len(latches)} configuration latches fixed to its image",
             "set_disable_timing -from A -to X [get_cells -hierarchical *actor_cut_buf] ;# (no-op if absent)",
             "unset_disable_timing -from A -to X [get_cells -hierarchical *actor_cut_buf]"]
    for name, i in sorted(latches.items(), key=lambda kv: kv[1]):
        v = vector >> i & 1
        ones += v
        lines.append(f"set_case_analysis {v} [get_pins {{{tcl_name(name)}/Q}}]")
    stored = set(latches.values())
    lost = [i for i in range(vector.bit_length()) if vector >> i & 1 and i not in stored]
    Path(out).write_text("\n".join(lines) + "\n")
    print(f"{Path(stem).name}: {len(latches)} latches, {ones} set to 1; "
          f"{len(lost)} image 1-bits have no latch (PE-held words or unstored)")


if __name__ == "__main__":
    main()
