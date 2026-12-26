"""Test a shared secondary writer on the selectable-T5 triple-UART fixtures."""
import argparse
import json
from pathlib import Path
from flex_overlay import ROOT, overlay, adapt

HERE = Path(__file__).resolve().parent

SITES = (6, 7, 9, 10, 13)
# One bit per shifter. The ordinary primary stream always takes priority.
MESH = """
  wire [7:0] rx_mask;
  config_block #(.BASE(329), .MASK(8'h1f)) log_cfg(
    .strobe(cfg_strobe), .rn(cfg_rn), .addr(cfg_addr), .data(cfg_data), .q(rx_mask));
  wire logging = |rx_mask;
  wire [14:0] log_source, log_grant;
  wire log_valid;
  wire [7:0] log_data;
  wire [4:0] selected_rx = rx_mask[4:0] & ~{take_rx[0][13],take_rx[0][10],
                                            take_rx[0][9],take_rx[0][7],take_rx[0][6]};
  assign log_source = {1'b0,selected_rx[4],2'b0,selected_rx[3:2],1'b0,selected_rx[1:0],6'b0};
  wire [4:0] log_ack;
  assign log_grant = {1'b0,log_ack[4],2'b0,log_ack[3:2],1'b0,log_ack[1:0],6'b0};
  shared_rx logger(.clk(clk), .run(run && rst_n && logging),
    .request(selected_rx & {rx_req[13],rx_req[10],rx_req[9],rx_req[7],rx_req[6]}),
    .eop({rx_eop[13],rx_eop[10],rx_eop[9],rx_eop[7],rx_eop[6]}),
    .error({rx_err[13],rx_err[10],rx_err[9],rx_err[7],rx_err[6]}),
    .bytes({rx_byte[13],rx_byte[10],rx_byte[9],rx_byte[7],rx_byte[6]}),
    .grant(log_ack), .valid(log_valid), .ready(wr2_ready), .data(log_data));
  assign wr2_valid = logging ? log_valid : stream_valid[1];
  assign wr2_data = logging ? log_data : stream_rx[1][7:0];
"""

# The host sees only committed SRAM records. No peeking into DUT state.
READ = """
                    if stream_port == 'log':
                        end = await port.written2()
                        while log_pos[0] + 2 <= end:
                            address = rx_base + rx_capacity + log_pos[0]
                            tag = await port.mem(address)
                            byte = await port.mem(address + 1)
                            if tag not in log_names:
                                raise Failure(f'unexpected stream or status {tag}')
                            port.got[log_names[tag]].append(byte)
                            log_pos[0] += 2
                        return len(port.got[name])
"""


def replace(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f'expected one occurrence of {before}')
    return text.replace(before, after)


def install(dest):
    mesh = dest / 'src/mesh.v'
    rtl = mesh.read_text()
    start = rtl.index('  // Byte 329 belongs')
    end = rtl.index('  assign rd2_ready', start)
    rtl = rtl[:start] + MESH + """
  assign page_mode = 0;
  assign page_offset = 0;
  assign page_counts = 0;
""" + rtl[end:]
    rtl = replace(rtl, 'take_rx[0][c] || take_rx[1][c] || (page_mode && extra[c])',
                  'take_rx[0][c] || (logging ? log_source[c] : take_rx[1][c])')
    rtl = replace(rtl, """take_rx[1][c] ? secondary_ready :
                     page_mode && extra[c] ? page_ack[1] : primary_ready""",
                  'log_source[c] ? log_grant[c] : take_rx[1][c] ? wr2_ready : primary_ready')
    mesh.write_text(rtl + '\n' + (HERE / 'shared_rx.sv').read_text())
    runner = dest / 'test/cocotb_tests/runner.py'
    src = replace(runner.read_text(), "        writer2 = 'writer2' in ports", """
        log_names = {s['tag']: n for n, s in interface['streams'].items() if s['port'] == 'log'}
        log_pos = [0]
        for n in log_names.values():
            port.got[n] = []
        writer2 = 'writer2' in ports or bool(log_names)""")
    runner.write_text(replace(src, '                async def have():',
                              '                async def have():' + READ))


def configure(target, pages):
    for path in target.glob('*.mesh.json'):
        stem = str(path)[:-10]
        meta = json.loads(path.read_text())
        if pages and sum(s['port'] == 'page' for s in meta['streams'].values()) == 2:
            continue
        vector = Path(stem + '.hex')
        words = [int(x, 16) for x in vector.read_text().splitlines()]
        second = words[243] >> 21 & 15
        mask = 0
        for stream in meta['streams'].values():
            if stream['port'] in ('host', 'writer2'):
                tag = SITES.index(stream.get('cell', second))
                assert not mask & (1 << tag)
                mask |= 1 << tag
                if pages:
                    stream.update(port='page', page=int(stream['port'] == 'host'))
                else:
                    stream.update(port='log', tag=tag)
        assert 2 <= mask.bit_count() <= (2 if pages else 5)
        assert words[82] & 0xff00 == 0
        assert words[243] >> 29 & 1, 'secondary DMA disabled'
        primary = words[243] >> 13 & 15
        assert primary not in [site for k, site in enumerate(SITES) if mask >> k & 1]
        words[82] |= mask << 8
        vector.write_text(''.join(f'{x:08x}\n' for x in words))
        path.write_text(json.dumps(meta, indent=2))
        load = Path(stem + '.load.json')
        obj = json.loads(load.read_text())
        ops = obj['load']
        i = next(i for i, op in enumerate(ops) if i and op["addr"] > 4096 + 329)
        ops.insert(i, dict(op='write', addr=4096+329, value=mask))
        load.write_text(json.dumps(obj, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('cases', type=Path)
    parser.add_argument('--pages', action='store_true')
    args = parser.parse_args()
    dest = args.directory.resolve()
    if ROOT / 'build' not in dest.parents:
        parser.error('use a new directory under this checkout’s build/')
    overlay(dest)
    adapt(args.cases, dest)
    if not args.pages:
        install(dest)
    configure(dest / "compiled", args.pages)
