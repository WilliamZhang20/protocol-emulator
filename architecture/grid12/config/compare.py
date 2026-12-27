"""Emit isolated, synthesis-only alternatives for the 14-page loader.

Use the production latch masks and exact logical image in every page trial.
Only the upper select changes. A token advances at the first staged byte
of each group, a clock before the latch gate opens.
"""
import argparse
from pathlib import Path
import gc
import re
from peak import Peak, family_closure, family
from architecture.peak_lower import lower
from architecture.grid12.verification.prove import lowered


@family_closure
def serial(family):
    Bit = family.Bit
    Byte = family.BitVector[8]

    class Serial(Peak):
        def __call__(self, shift_data: Byte, incoming: Bit) -> Byte:
            return Byte([incoming]+list(shift_data[:7]))
    return Serial


@family_closure
def byte_token(family):
    Bit = family.Bit
    Mask = family.BitVector[64]

    class ByteToken(Peak):
        def __call__(self, byte_mask: Mask, clear: Bit, advance: Bit) -> Mask:
            return Mask([clear.ite(Bit(i==0),advance.ite(byte_mask[(i-1)%64],byte_mask[i]))
                         for i in range(64)])
    return ByteToken


def bank_trials(out, yosys):
    for name, model in [('config_shift',serial), ('config_byte_token',byte_token)]:
        gc.collect()
        lower(model,name,out/name)
        lowered(family.SMTFamily(),model,name,yosys,out/(name+'.v'))
    f = family.PyFamily()
    shift = serial(f)()
    select = byte_token(f)()
    word = f.BitVector[8](0)
    mask = f.BitVector[64](0)
    for i in range(64):
        mask = select(mask,f.Bit(i==0),f.Bit(1))
        assert int(mask)==1<<i
        for j in reversed(range(8)):
            word = shift(word, f.Bit((i>>j)&1))
        assert int(word)==i


@family_closure
def token(family):
    Bit = family.Bit
    Group = family.BitVector[14]
    Index = family.BitVector[6]

    class Token(Peak):
        def __call__(self, current: Group, clear: Bit, write: Bit, offset: Index) -> Group:
            advance = write & (offset == 0)
            rotated = [current[13]] + list(current[:13])
            return Group([clear.ite(Bit(i == 13), advance.ite(rotated[i], current[i]))
                          for i in range(14)])
    return Token


def page_trial(out, yosys):
    path = out/'page_token'
    lower(token, 'page_token', path)
    lowered(family.SMTFamily(), token, 'page_token', yosys, path.with_suffix('.v'))
    f = family.PyFamily()
    step = token(f)()
    state = f.BitVector[14](0)
    for i in range(-1,896):
        state = step(state, f.Bit(i < 0), f.Bit(i >= 0), f.BitVector[6](i & 63))
        assert int(state) == 1 << (13 if i < 0 else i//64)

    def source(name):
        return Path('src', name+'.v').read_text()
    def write(name, body):
        (out/(name+'.v')).write_text(body)
    # Staged lower address bits remain in the shared memory command flops.
    top = source('project').replace('  temporal_soc fabric(', '''
  reg [13:0] token_q;
  wire [13:0] token_d;
  page_token chain(token_q,cfg_clear,cfg_we,cfg_addr[5:0],token_d);
  always @(posedge clk) token_q <= token_d;
  temporal_soc fabric(''').replace('.cfg_addr(mem_addr)', '.cfg_addr({token_q,mem_addr[5:0]})')
    write('project',top+'\n'+path.with_suffix('.v').read_text())
    block = source('config_block').replace('config_block #(', 'page_block #(')
    block = re.sub(r'\[10:0\] +addr,', '[19:0] addr,',block)
    block = re.sub(r'`ifdef GRID12.*?for \(j =', '''wire en = strobe && addr[6+ADDR/64] && addr[5:0]==ADDR[5:0];
      for (j =''',block, flags=re.S)
    write('config_block',source('config_block')+'\n'+block)
    for name in ('temporal_soc','temporal_array','temporal_grid'):
        body = re.sub(r'\[10:0\] +cfg_addr,', '[19:0] cfg_addr,',source(name))
        if name == 'temporal_array':
            body = body.replace('cfg_addr[10:6]==p','cfg_addr[6+p]')
        else:
            body = body.replace('config_block #(', 'page_block #(')
        write(name,body)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory',type=Path)
    parser.add_argument('--yosys',default='yosys')
    args = parser.parse_args()
    args.directory.mkdir(parents=True,exist_ok=True)
    page_trial(args.directory,args.yosys)
    bank_trials(args.directory,args.yosys)
