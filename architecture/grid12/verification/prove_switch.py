"""Compare the complete configured grid with an independent XY specification."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from peak import family
from architecture.grid12.verification.prove import lowered
from architecture.grid12.interconnect.switch import switch


def sweep():
    """Exercise the Python family on disconnect, injection, straight and turn codes."""
    f = family.PyFamily()
    box = switch(f)()
    for code in range(16):
        setting = f.BitVector[56](code * 0x11111111111111)
        for source in range(18):
            taps = f.BitVector[4]((1<<source) & 15)
            incoming = f.BitVector[14]((1<<source)>>4)
            got = int(box(taps,incoming,setting))
            for k in range(14):
                lanes = (range(3) if k<3 else range(3,6) if k<6 else
                         range(10) if k<10 else (*range(6),*range(10,14)))
                choices = [None,0,1,2,3]+[4+i for i in lanes]
                assert bool(got & (1<<k)) == (code<len(choices) and choices[code]==source)
    print('PASS PEak Python switch truth tables')


def reference(module):
    """Free exactly the physical route bits, including unused codes, after loading."""
    cells = module['cells']
    latches = {c['connections']['Q'][0]:c for c in cells.values() if c['type']=='$adlatch'}
    bits, enables = [], []
    lines = ['module compare(input [47:0] taps, input [41:0] events, '
             'input [417:0] routes, input strobe, input [10:0] addr, output mismatch);',
             'wire [719:0] actual, expected; wire [417:0] gates, enable_ref;',
             "temporal_grid dut(.cfg_strobe(strobe),.cfg_rn(1'b1),.cfg_addr(addr),"
             ".cfg_data(8'b0),.taps(taps),.events(events),.routes(routes),.sources(actual),.gates(gates));"]
    for p in range(12):
        lines.append(f'wire [13:0] a{p}, y{p};')
    for p in range(12):
        row, col = divmod(p,4)
        code = module['netnames'][f'site[{p}].sw.code']['bits']
        lines.append(f'assign expected[{60*p}+:60]={{events,a{p},taps[{4*p}+:4]}};')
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
            lines.append(f'assign a{p}[{k}]={source};')
            width = (3 if k<6 else 4) if exists else 0
            nibble = code[4*k:4*k+4]
            assert nibble[width:]==['0']*(4-width)
            if not exists:
                lines.append(f'assign y{p}[{k}]=0;')
                continue
            pad = '' if width==3 else "1'b0,"
            lines.append(f"wire [{(1<<width)-1}:0] pool{p}_{k}="
                         f"{{{pad}{choices},taps[{4*p}+:4],1'b0}};")
            lines.append(f'assign y{p}[{k}]=pool{p}_{k}[routes[{len(bits)}+:{width}]];')
            for j,q in enumerate(nibble[:width]):
                latch = latches[q]
                pins, params = latch['connections'], latch['parameters']
                assert pins['ARST']==module['ports']['cfg_rn']['bits']
                assert int(params['ARST_POLARITY'],2)==0 and params['ARST_VALUE']=='0'
                assert int(params['EN_POLARITY'],2)==1
                assert pins['D']==[module['ports']['cfg_data']['bits'][4*(k%2)+j]]
                address = 768 + 7*p + k//2
                lines.append(f'assign enable_ref[{len(bits)}]=strobe && addr=={address};')
                enables.extend(pins['EN'])
                bits.append(q)
    assert len(bits)==len(latches)==418 and set(bits)==latches.keys()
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
    print('PASS acyclic GRID12 mesh, 418 free route bits, all 720 sink-source bits')


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys',default='yosys')
    args = parser.parse_args()
    sweep()
    lowered(family.SMTFamily(),switch,'temporal_switch_kernel',args.yosys,'src/temporal_grid.v')
    prove_grid(args.yosys)
