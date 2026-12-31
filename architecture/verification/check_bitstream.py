"""Audit the revision 7 storage map against elaborated configuration latches."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from architecture.sources import FILES
from architecture.verification.fixtures import ROOT, suite
from architecture.verification.host_load import load_sequence


def ones(n):
    return (1 << n) - 1


def layout():
    """Independent byte addresses and bit masks from the revision 7 ABI."""
    blocks = {}

    def add(path, base, size, mask=None):
        blocks[path] = (base, size, ones(size*8) if mask is None else mask)

    for i, role in enumerate('LTLTSLTSSTLS'):
        tile = f'array.cell_block[{i}].'
        logic = role == 'L'
        add(tile+'connections_cfg', 0 if logic else 10, 3, 0xe7ff if logic else 0x67ff)
        if i in (0, 1, 4):
            add(tile+'corner.gpio_cfg', 3 if logic else 14, 2)
        if logic:
            add(tile+'paired.tile.config_', 0, 64, ones(192) << 48 | ones(200) << 312)
        else:
            pe = tile+'programmable.tile.'
            add(pe+'core.instructions', 0, 10)
            add(pe+'core.operands', 48, 6)
            add(pe+'data_config', 13, 1)
            add(pe+'paging', 16, 1, 0xff if role == 'S' else 1)
            add(pe+'selectors', 24, 9, ones(72) if role == 'S' else ones(72) ^ (3 << 54))
        if role == 'S':
            add(pe+'serial_config.policy', 19, 2, 0x7ff)
            add(f'port[{i}].serial.framing', 64*i+33, 1)
            add(f'port[{i}].serial.frame_fields', 64*i+17, 2, 0xffff)
        y, x = divmod(i, 4)
        mask = (0x777 if x < 3 else 0) | (0x777000 if x else 0)
        mask |= (0xffff << 24 if y else 0) | (0xffff << 40 if y < 2 else 0)
        if i in (0, 1, 4):
            mask |= 0x888 | (0xfff << (24 if i == 1 else 12))
        add(f'array.grid.site[{i}].sw.routes', 768+7*i, 7, mask)

    for b, site in enumerate((8, 11)):
        add(f'integrity[{b}].program_bits', 64*site+38, 10)
        add(f'integrity[{b}].dma_routes', 64*site+54, 2, 0xfff)
    add('field_rules', 102, 8)
    add('filter_config', 290, 4, 0x7f7fffff)
    add('packet_config', 294, 1)
    add('fcs_config', 295, 9)
    add('packet_rules', 310, 1, 0x3f)
    add('header_config', 311, 3)
    add('direct_routes', 314, 3)
    add('reader_select', 317, 1, 0x1f)
    add('endpoints', 852, 4)
    add('pads', 856, 40, sum(ones(76) << (80*i) for i in range(4)))
    return blocks


def inspect_block(mod):
    params = mod['parameter_default_values']
    base, size, mask = (int(params[k], 2) for k in ('BASE','BYTES','MASK'))
    ports = {k: v['bits'] for k,v in mod['ports'].items()}
    enables = {}
    for cell in mod['cells'].values():
        if cell['type'] != 'temporal_byteenable':
            continue
        c = cell['connections']
        assert c['strobe'] == ports['strobe'] and c['addr'] == ports['addr']
        target = int(''.join(reversed(c['target'])), 2)
        enables[c['result'][0]] = target
    stored = 0
    for cell in mod['cells'].values():
        if cell['type'] != 'config_latch':
            continue
        c = cell['connections']
        pos = ports['q'].index(c['q'][0])
        assert c['d'] == [ports['data'][pos%8]] and c['rn'] == ports['rn']
        assert enables[c['en'][0]] == base + pos//8
        assert not stored & (1 << pos)
        stored |= 1 << pos
    assert stored == mask and len(ports['q']) == size*8
    assert all(q == '0' or (mask >> j) & 1 for j,q in enumerate(ports['q']))
    return base, size, mask


def check_locality(soc):
    """Trace the new controls to their physical register banks before flattening."""
    cells = soc['cells']
    def pins(name):
        return cells[name]['connections']

    trailers = pins('array')['west_trailers']
    assert len(trailers) == 4
    assert pins('west_metadata')['middle'][:2] == trailers[:2]
    assert pins('west_metadata')['bottom'][:2] == trailers[2:]
    decision = pins('decisions')
    assert decision['taps'] == pins('array')['taps'][:4]
    assert decision['route'] == pins('reader_select')['q'][:5]
    assert decision['result'][4:] == pins('ownership')['commit'] + pins('ownership')['retry']
    assert decision['packet_commit'] == pins('monitor')['commit']
    assert decision['packet_retry'] == pins('monitor')['retry']
    history = [cell['connections'] for cell in cells.values() if cell['type'] == '$dff'
               and cell['connections']['Q'] == decision['current']]
    assert len(history) == 1 and history[0]['D'] == decision['result'][:4]
    assert history[0]['CLK'] == soc['ports']['clk']['bits']
    for site in (4, 7, 8, 11):
        prefix = f'port[{site}].serial.'
        formatter = pins(prefix+'format_byte')
        assert formatter['framing'] == pins(prefix+'frame_fields')['q'][:8]
        assert formatter['raw'] == pins('array')['capture_words'][16*site:16*site+16]
        assert formatter['shift'] == pins(prefix+'host_step')['result'][18:21]
        publication = pins(prefix+'publish_byte')
        assert publication['events'] == pins('array')['frame_events'][4*site:4*site+4]
        assert publication['data'] == formatter['result'][16:]
        assert any(c['type'] == '$dff' and c['connections']['D'] == publication['result']
                   and c['connections']['Q'] == publication['current']
                   and c['connections']['CLK'] == soc['ports']['clk']['bits'] for c in cells.values())


def check_frame_wiring(tile):
    cells = tile['cells']
    core = cells['core']['connections']
    policy = cells['serial_config.policy']['connections']['q']
    fifo = cells['ownership']['connections']
    data = cells['select_data']['connections']
    assert core['policy'] == policy[:10] and fifo['auto_commit'] == policy[10:11]
    assert fifo['last'] == core['last'] and fifo['admit'] == core['tx_ready']
    assert fifo['result'][:1] == core['tx_valid']
    assert fifo['result'][1:2] == tile['ports']['tx_ready']['bits']
    assert data['result'][:2] == core['din'] + core['late_din']
    assert data['pc'] == core['pc_out'][:2]
    for before, after in ((data['result'][2:], data['previous']), (fifo['result'][2:], fifo['held'])):
        assert any(c['type'] == '$dff' and c['connections']['D'] == before
                   and c['connections']['Q'] == after and c['connections']['CLK'] == core['clk']
                   for c in cells.values())


def audit(modules):
    check_locality(modules['temporal_soc'])
    expected = layout()
    image = 0

    def visit(name, path):
        nonlocal image
        mod = modules[name]
        if 'serial_config.policy' in mod['cells']:
            check_frame_wiring(mod)
        if mod.get('attributes', {}).get('hdlname') == 'config_block' or name == 'config_block':
            actual = inspect_block(mod)
            assert expected.pop(path) == actual, (path, actual)
            base, size, mask = actual
            if path.startswith('array.cell_block['):
                site = int(path.split('[')[1].split(']')[0])
                assert base + size <= 64
                base += site*64
            assert base + size <= 896
            bits = mask << (8*base)
            assert image & bits == 0, f'overlapping configuration at {path}'
            image |= bits
            return
        for key, cell in mod['cells'].items():
            if cell['type'] in modules:
                visit(cell['type'], f'{path}.{key}' if path else key)

    visit('temporal_soc', '')
    assert not expected, expected.keys()
    return image


def validate(data, mask):
    if len(data) != 896:
        raise ValueError('expected 896 bytes')
    excess = int.from_bytes(data, 'little') & ~mask
    if excess:
        raise ValueError(f'unstored bit in byte {(excess.bit_length()-1)//8}')
    for site in (1, 3, 6, 9):
        words = int.from_bytes(data[64*site:64*site+10], 'little')
        for pc in range(4):
            if (words >> (20*pc+17)) & 7 >= 6:
                raise ValueError(f'serial opcode on timer {site} row {pc}')
    for site in (4, 7, 8, 11):
        base = 64 * site
        if data[base + 16] & data[base + 20] & 4:
            raise ValueError(f'conflicting TX commit sources at site {site}')
    tx0, rx0, tx1, rx1 = data[852:856]
    if tx0 not in (0,5,9) or rx0 not in (0,5,9) or tx1 not in (0,8,12):
        raise ValueError('invalid DMA endpoint')
    if rx1 not in (0,8,12,0x8c,0xc8):
        raise ValueError('invalid east receive pair')


def reject_corruption(mask):
    for addr, value, error in [(895, 128, 'unstored'), (66, 12, 'serial opcode'),
                               (852, 8, 'DMA endpoint'), (855, 0x88, 'receive pair'),
                               (276, 4, 'TX commit'), (896, 0, '896 bytes')]:
        data = bytearray(896)
        if error == 'TX commit':
            data[272] = 4
        data[addr:addr+1] = bytes([value])
        try:
            validate(data, mask)
        except ValueError as exc:
            if error not in str(exc):
                raise
        else:
            raise AssertionError(f'accepted corruption at {addr}')


def run(yosys, images):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'map.json'
        sources = ' '.join('src/'+f for f in FILES)
        subprocess.run([yosys, '-q', '-p',
            f'read_verilog -nosynthesis -sv -DGRID12 -DLUT_CASCADE {sources}; '
            f'hierarchy -top temporal_soc; proc; write_json "{path}"'], check=True)
        mask = audit(json.loads(path.read_text())['modules'])
    print(f'PASS {len(layout())} configuration blocks, {bin(mask).count("1")} distinct latch bits')
    reject_corruption(mask)
    count = 0
    for group in ('compiled_sw', 'compiled_nibble_sw', 'regressions'):
        for name, (data, meta) in suite(ROOT/group).items():
            validate(data, mask)
            seq = load_sequence(data, meta)
            writes = seq['load'][1:-2]
            assert len(writes) == 896 and seq['revision'] == 7
            for i, w in enumerate(writes):
                assert w == dict(op='write', addr=4096+i, value=data[i]), (name, i)
            count += 1
    assert count == 98
    binaries = sorted(Path('test/stream/fixtures').glob('*.bin')) + images
    for path in binaries:
        try:
            validate(path.read_bytes(), mask)
        except ValueError as exc:
            raise ValueError(f'{path}: {exc}') from exc
    print(f'PASS {count} host streams, {len(binaries)} raw images and six rejected mutations')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys', default='yosys')
    parser.add_argument('images', nargs='*', type=Path)
    args = parser.parse_args()
    run(args.yosys, args.images)
