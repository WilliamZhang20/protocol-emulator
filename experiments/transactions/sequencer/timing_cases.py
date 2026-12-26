"""Constrain every physical configuration latch for a uniform Q timing replay."""
import re
import sys
from pathlib import Path
from uniform import ROOT, LAYOUT
from migrate import read
from tools.sta.config_case import find_latches, tcl_name


def latch_map(text):
    mapping = find_latches(text)
    names = set(re.findall(r'\\(\S+\.latch_\.latch\.u) ',text))
    fields = {'intervals':20, 'operation':28, 'return_cfg':29, 'format_cfg':46}
    for name in names:
        block,b,k = re.fullmatch(r'(.+)\.byte_q\[(\d+)\]\.stored\.bit_\[(\d+)\]\.latch_\.latch\.u',name).groups()
        m = re.search(r'cells\[(\d+)\]\.shifter\.(?:tile\.)?(\w+)$',block)
        if m and m[2] in fields:
            base = 64*int(m[1])+fields[m[2]]
        elif (m := re.search(r'group_(\d+)\.routes$',block)):
            base = 64*int(m[1])+28
        elif (m := re.search(r'switch_\[(\d+)\]\.cb\.config_$',block)):
            base = 64*LAYOUT[int(m[1])]
        else:
            continue
        mapping[name] = 8*(base+int(b))+int(k)
    if set(mapping) != names or not names or len(set(mapping.values())) != len(names):
        raise ValueError('configuration latch coverage or ownership mismatch')
    return mapping


def generate(chip, physical):
    netlist, = physical.glob('src/runs/cost/06*/*.nl.v')
    mapping = latch_map(netlist.read_text())
    out = physical/'cases'
    out.mkdir(exist_ok=True)
    images = sorted(chip.glob('compiled*sw/*.hex'))
    if len(images)!=84:
        raise ValueError('expected both pin suites')
    for path in images:
        v = read(path)
        (out/f'{path.parent.name}-{path.stem}.tcl').write_text(''.join(
            f'set_case_analysis {v >> i & 1} [get_pins {{{tcl_name(name)}/Q}}]\n'
            for name,i in mapping.items()))
    print(len(mapping),'latches per image')


if __name__ == '__main__':
    generate(*map(Path,sys.argv[1:]))
