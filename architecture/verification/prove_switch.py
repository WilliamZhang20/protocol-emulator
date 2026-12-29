"""Compare the complete configured grid with an independent XY specification."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from peak import family
from architecture.verification.prove import lowered
from architecture.interconnect.switch import switch


def sweep():
    """Exercise the Python family on disconnect, injection, straight and turn codes."""
    f = family.PyFamily()
    box = switch(f)()
    for code in range(16):
        setting = f.BitVector[56](code * 0x11111111111111)
        for source in range(18):
            taps = f.BitVector[4]((1<<source) & 15)
            incoming = f.BitVector[14]((1<<source)>>4)
            got = int(box(taps,incoming,setting,f.BitVector[16](0),f.BitVector[12](0)))
            for k in range(14):
                lanes = (range(3) if k<3 else range(3,6) if k<6 else
                         range(10) if k<10 else (*range(6),*range(10,14)))
                choices = [None,0,1,2,3]+[4+i for i in lanes]
                assert bool(got & (1<<k)) == (code<len(choices) and choices[code]==source)
    for index in range(16):
        for pin in range(16):
            got = box(f.BitVector[4](0), f.BitVector[14](0), f.BitVector[56](0xfff0000000888),
                      f.BitVector[16](1<<pin), f.BitVector[12](index*0x111))
            assert int(got) == (0x1c07 if pin == index else 0)
    print('PASS PEak Python switch truth tables')


def reference(module):
    """Free exactly the physical route bits, including unused codes, after loading."""
    cells = module['cells']
    latches = {c['connections']['Q'][0]:c for c in cells.values() if c['type']=='$adlatch'}
    bits, enables = [], []
    lines = ['module compare(input [47:0] taps, input [41:0] events, '
             'input [11:0] edge_inputs, input [462:0] routes, input strobe, input [10:0] addr, output mismatch);',
             'wire [215:0] actual, expected; wire [462:0] gates, enable_ref;',
             "temporal_grid dut(.cfg_strobe({6{strobe && addr[10:7]==4'd6}}),.cfg_rn(1'b1),.cfg_addr({6{addr[6:0]}}),"
             ".cfg_data(48'b0),.taps(taps),.events(events),.edge_inputs(edge_inputs),.routes(routes),.sources(actual),.gates(gates));"]
    lines.append("wire [15:0] io={events[35:32],events[11:0]};")
    for p in range(12):
        lines.append(f'wire [13:0] a{p}, y{p};')
    for p in range(12):
        row, col = divmod(p,4)
        code = module['netnames'][f'site[{p}].sw.code']['bits']
        local = p in (0,1,4)
        base = 6 if p == 1 else 3
        lines.append(f'assign expected[{18*p}+:18]={{a{p},taps[{4*p}+:4]}};')
        lines.append(f'wire [55:0] cfg{p};')
        for k in range(14):
            # Incoming predecessor, outgoing boundary, old selector ordering.
            if k<3:
                prev, exists, choices = p-1 if col else None, col<3, f"a{p}[2:0]"
            elif k<6:
                prev, exists, choices = p+1 if col<3 else None, col>0, f"a{p}[5:3]"
            elif k<10:
                prev, exists, choices = p+4 if row<2 else None, row>0, f"a{p}[9:0]"
            else:
                prev, exists, choices = p-4 if row else None, row<2, f"a{p}[13:10],a{p}[5:0]"
            source = '0' if prev is None else f'y{prev}[{k}]'
            if prev is None and k < 6 and row:
                source = f'edge_inputs[{6*(row-1)+k}]'
            lines.append(f'assign a{p}[{k}]={source};')
            width = (3 if k<6 else 4) if exists else 0
            if local and (k < 3 or base <= k < base+3):
                width = 4
            nibble = code[4*k:4*k+4]
            assert nibble[width:]==['0']*(4-width)
            field = f'cfg{p}[{4*k}+:4]'
            value = f'routes[{len(bits)}+:{width}]' if width else '0'
            lines.append(f'assign {field}={value};')
            if not exists:
                lines.append(f'assign y{p}[{k}]=0;')
            else:
                pad = "8'b0" if k < 6 else "1'b0"
                lines.append(f"wire [15:0] pool{p}_{k}="
                             f"{{{pad},{choices},taps[{4*p}+:4],1'b0}};")
                select = f'pool{p}_{k}[{field}]'
                if local and (k < 3 or 10 <= k < 13):
                    offset = 4*(base+(k if k<3 else k-10))
                    select = f'{field}=={8 if k<3 else 15} ? io[cfg{p}[{offset}+:4]] : {select}'
                lines.append(f'assign y{p}[{k}]={select};')
            for j,q in enumerate(nibble[:width]):
                latch = latches[q]
                pins, params = latch['connections'], latch['parameters']
                assert pins['ARST']==module['ports']['cfg_rn']['bits']
                assert int(params['ARST_POLARITY'],2)==0 and params['ARST_VALUE']=='0'
                assert int(params['EN_POLARITY'],2)==1
                assert pins['D']==[module['ports']['cfg_data']['bits'][8*(p//2)+4*(k%2)+j]]
                address = 768 + 7*p + k//2
                lines.append(f'assign enable_ref[{len(bits)}]=strobe && addr=={address};')
                enables.extend(pins['EN'])
                bits.append(q)
    assert len(bits)==len(latches)==463 and set(bits)==latches.keys()
    module['cells'] = {n:c for n,c in cells.items() if c['type'] not in ('$adlatch','$scopeinfo')}
    module['ports']['routes'] = dict(direction='input',bits=bits)
    module['netnames']['routes'] = dict(hide_name=0,bits=bits,attributes={})
    module['ports']['gates'] = dict(direction='output',bits=enables)
    module['netnames']['gates'] = dict(hide_name=0,bits=enables,attributes={})
    return '\n'.join(lines+['assign mismatch=(|(actual^expected)) | (|(gates^enable_ref));','endmodule'])


def prove_grid(yosys):
    with tempfile.TemporaryDirectory() as work:
        net = Path(work)/'grid.json'
        spec = Path(work)/'compare.sv'
        def run(script):
            subprocess.run([yosys,'-q','-p',script],check=True)
        run('read_verilog -sv -nosynthesis src/temporal_grid.v src/switch_track_buf.v '
            'src/config_block.v src/config_latch.v; hierarchy -check -top temporal_grid; '
            f'proc; flatten; check -assert; scc -expect 0; write_json "{net}"')
        module = json.loads(net.read_text())['modules']['temporal_grid']
        spec.write_text(reference(module))
        net.write_text(json.dumps({'modules':{'temporal_grid':module}}))
        run(f'read_json "{net}"; read_verilog -sv "{spec}"; prep -top compare -flatten; '
            'techmap; opt; check -assert; scc -expect 0; sat -verify -prove mismatch 0')
    print('PASS acyclic GRID12 mesh, 463 free route bits, all 216 mesh output bits')


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys',default='yosys')
    args = parser.parse_args()
    sweep()
    lowered(family.SMTFamily(),switch,'temporal_switch_kernel',args.yosys,'src/temporal_grid.v')
    prove_grid(args.yosys)
