"""Add dual-CRC receive taps and H6 to the compiler's ordinary GRID15 edge rounds."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'protocol-emulator-compiler'))
from fabric_graph import exhaustive, grid15


def main():
    data = exhaustive.cases(grid15.build(), grid15.anchor)
    data['graph'] = grid15.NAME + '_dual'
    data['source'] = 'fabric_graph/grid15.py + tools/sta/grid15_cases.py'
    for r in data['rounds']:
        fields = {lo: code for lo, _, code in r['fields']}
        # The old sixth input of slot 6 is now H6.end. The word gate
        # has an independent selector and the same source list.
        r['fields'].append([392*8, 5, fields[6*512+217]])
        # Turn off all extra injections while measuring the base switch paths.
        for cell, mask in ((3, 0x0fffffff), (4, 0x0ff00fff), (7, 0xfffff),
                           (6, 0x03f), (9, 0xfff), (10, 0xfc0), (13, 0xfc0)):
            r['fields'].extend([cell*512+i, 2, 0] for i in range(0, 28, 2) if mask >> i & 1)
        for a, b, key in list(r['edges']):
            src, dst = key.split('|')
            if dst == 'word_gate':
                r['edges'].append([a, grid15.anchor(('sink', 7, 5)).replace('cells[7]', 'cells[6]'),
                                   src+'|sink/6/5'])
            # The main CRC replaces the owner's four locals with northbound
            # tracks from switch 11. Aux samples the unmodified T4 list.
            if dst not in ('sink/3/0', 'sink/4/0'):
                continue
            cell = int(dst.split('/')[1])
            code = fields[cell*512+192]
            if cell == 3 and code < 6:
                node = ('track', 11, 6+code-2)
                a = grid15.anchor(node)
                src = '/'.join(map(str, node))
            name, base, count = ('cb_inputs', 200, 5) if cell == 3 else ('aux_inputs', 260, 4)
            for i in range(count):
                dest = f'fabric.fabric.{name}.sink[{i}].used.tap.fabric_tap_cell'
                r['edges'].append([a, dest, f'{src}|{name}/{i}'])
                r['fields'].append([8*base+5*i, 5, code])
        for edge in r['edges']:
            edge[1] = edge[1].replace('cells[6].crc.', 'cells[6].shifter.')
    Path(__file__).with_name('edges_grid15.json').write_text(json.dumps(data, indent=0)+'\n')


if __name__ == '__main__':
    main()
