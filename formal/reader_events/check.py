"""Translate the generated DMA decision netlist to Boolean expressions for Lean."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

TOP = 'temporal_reader_events'
INPUTS = dict(run=1, route=5, taps=4, reserved=1, start=1, error=1,
              busy=1, available=1, packet_commit=1, packet_retry=1, current=4)


def translate(module):
    ports = module['ports']
    if set(ports) != set(INPUTS) | {'result'}:
        raise ValueError('unexpected decision interface')
    names = {'0': 'false', '1': 'true'}
    pos = 0
    for key, width in INPUTS.items():
        port = ports[key]
        if port['direction'] != 'input' or len(port['bits']) != width:
            raise ValueError(key)
        for index, net in enumerate(port['bits']):
            if net in names:
                raise ValueError('aliased input')
            names[net] = f'q[{index}]' if key == 'current' else f'i[{pos}]'
            pos += 1
    gates = {}
    for cell in module['cells'].values():
        kind, pins = cell['type'], cell['connections']
        if kind not in ('$_AND_', '$_NOT_') or any(len(v) != 1 for v in pins.values()):
            raise ValueError(kind)
        out, = pins['Y']
        if out in gates or out in names:
            raise ValueError('multiple drivers')
        gates[out] = (kind, pins)

    lines = ['def net (i : BitVec 17) (q : BitVec 4) : BitVec 6 :=']
    def term(net):
        if net not in names:
            kind, pins = gates.pop(net)
            a = term(pins['A'][0])
            expr = f'!{a}' if kind == '$_NOT_' else f"{a} && {term(pins['B'][0])}"
            names[net] = f'n{net}'
            lines.append(f'  let n{net} := {expr}')
        return names[net]

    output = ports['result']
    if output['direction'] != 'output' or len(output['bits']) != 6:
        raise ValueError('bad output')
    result = ' ++ '.join(f'BitVec.ofBool {term(n)}' for n in reversed(output['bits']))
    return '\n'.join(lines + ['  ' + result, ''])


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        script = (f'read_verilog -sv -defer src/temporal_soc.v; prep -top {TOP}; '
                  f'techmap; opt; aigmap; check -assert; write_json "{path}/net.json"')
        subprocess.run([os.getenv('YOSYS', 'yosys'), '-q', '-p', script], check=True)
        module = json.loads((path/'net.json').read_text())['modules'][TOP]
        source = Path(__file__).with_name('Reader.lean').read_text()
        (path/'Proof.lean').write_text(source.replace('-- NETLIST', translate(module)))
        subprocess.run(['lean', '-DwarningAsError=true', 'Proof.lean'], cwd=path, check=True)
        print('PASS generated reader decision gates agree with the contract on all traces')
