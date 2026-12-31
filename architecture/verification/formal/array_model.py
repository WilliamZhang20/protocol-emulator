"""Specialize the production RTL at the post-configuration boundary."""
import json
from pathlib import Path
import subprocess

import z3 as z

from architecture.verification.check_array import SOURCES
from architecture.mesh.fabric import TILES


class FrozenArray:
    """Elaborate once. Only the physical latch Q bits are replaced per image."""

    def __init__(self, yosys, directory):
        self.yosys = yosys
        self.wd = Path(directory)
        sources = ' '.join(f'src/{name}.v' for name in SOURCES)
        self.run(f'read_verilog -nosynthesis -sv -DGRID12 -DLUT_CASCADE {sources}; '
                 'hierarchy -top temporal_array; proc; flatten; write_json top.json')
        module = json.loads((self.wd/'top.json').read_text())['modules']['temporal_array']
        # Observe registered history before synthesis prunes unused bits.
        # Only the two west trailers leave the physical array.
        history = []
        for i, role in enumerate(TILES):
            if role != 'L':
                core = f'cell_block[{i}].programmable.tile.core.'
                word = module['netnames'][core+'rx_data']['bits']
                if role == 'S':
                    capture = module['netnames'][core+'capture_word']['bits']
                    assert module['ports']['capture_words']['bits'][16*i:16*i+16] == capture
                if i in (4, 8):
                    offset = 0 if i == 4 else 2
                    assert module['ports']['west_trailers']['bits'][offset:offset+2] == word[:2]
                history.extend(word)
            else:
                history.extend(['0'] * 16)
        module['netnames']['rx_data'] = dict(bits=history, hide_name=0, attributes={'keep': '1'})
        self.bits = {}

        def bind(net, base):
            for j, wire in enumerate(module['netnames'][net]['bits']):
                if isinstance(wire, int):
                    assert wire not in self.bits
                    self.bits[wire] = (base+j//8, j%8)

        for i, role in enumerate(TILES):
            prefix = f'cell_block[{i}].'
            bind(prefix+"cb_code", 64*i + (0 if role == "L" else 10))
            if i in (0,1,4):
                bind(prefix+"corner.gpio_code", 64*i + (3 if role == "L" else 14))
            bind(f'grid.site[{i}].sw.code', 768+7*i)
            if role == 'L':
                bind(prefix+'paired.tile.cc', 64*i)
            else:
                tile = prefix+'programmable.tile.'
                bind(tile+'core.code', 64*i)
                bind(tile+'mode', 64*i+16)
                if role == 'S':
                    bind(tile+'frame_policy', 64*i+19)
                bind(tile+"data_rows", 64*i+13)
                bind(tile+'bindings', 64*i+24)
                bind(tile+'core.constants', 64*i+48)
        cells = module['cells']
        latches = {c['connections']['Q'][0] for c in cells.values()
                   if c['type'] in ('$adlatch', '$dlatch')}
        assert latches == self.bits.keys(), 'configuration cut must cover exactly the latches'
        module['cells'] = {n:c for n,c in cells.items()
                           if c['type'] not in ('$adlatch', '$dlatch', '$scopeinfo')}
        module['netnames'] = {n:v for n,v in module['netnames'].items()
                              if not v['hide_name'] and self.bits.keys().isdisjoint(v['bits'])
                              and 'byte_q' not in n}
        self.connections = [(pins, port, wires) for c in module['cells'].values()
                            for pins in [c['connections']] for port,wires in pins.items()
                            if not self.bits.keys().isdisjoint(wires)]
        self.design = {'modules': {'temporal_array': module}}

    def run(self, script):
        for filename in ('top.json', 'fixed.json', 'array.smt2'):
            script = script.replace(filename, f'"{self.wd/filename}"')
        subprocess.run([self.yosys, '-q', '-p', script], check=True)

    def specialize(self, image, signals):
        values = {w:str(image[i] >> j & 1) for w,(i,j) in self.bits.items()}
        for pins, port, wires in self.connections:
            pins[port] = [values.get(w, w) for w in wires]
        (self.wd/'fixed.json').write_text(json.dumps(self.design))
        self.run('read_json fixed.json; opt_clean; opt -full; check -assert; '
                 'dffunmap; write_smt2 -wires array.smt2')
        return Relation((self.wd/'array.smt2').read_text(), signals)


class Relation:
    """Parse Yosys expressions once, then rename state variables per edge."""

    def __init__(self, source, signals, top='temporal_array'):
        sort = z.DeclareSort(f'{top}_s')
        self.now, self.after = z.Consts('s n', sort)
        extra = [f'(declare-const s |{top}_s|)(declare-const n |{top}_s|)',
                 f'(assert (|{top}_t| s n))']
        for k in signals:
            fn = f'|{top}_n {k}|'
            extra.append(f'(assert (= ({fn} s) ({fn} n)))')
        terms = z.parse_smt2_string(source + '\n'.join(extra))
        self.edge = terms[0]
        self.signals = {k:t.arg(0) for k,t in zip(signals, list(terms)[1:])}

    def state(self, i):
        return z.Const(f't{i}', self.now.sort())

    def wire(self, i, name):
        return z.substitute(self.signals[name], (self.now, self.state(i)))

    def step(self, i):
        return z.substitute(self.edge, (self.now, self.state(i)), (self.after, self.state(i+1)))
