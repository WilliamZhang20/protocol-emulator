"""Build a disposable RTL overlay and adapt the eleven triple-serial load scripts."""
import argparse
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def overlay(dest):
    dest.mkdir(exist_ok=False)
    shutil.copytree(ROOT / 'src', dest / 'src')
    timer = dest / 'src/tile_timer.v'
    timer.write_text(timer.read_text().replace('output wire [3:0]  locals,',
        'output wire shift_tick, output wire [3:0] locals,').replace(
        'wire [5:0] s;', 'wire [5:0] s; assign shift_tick = s[1];'))
    mesh = dest / 'src/mesh.v'
    rtl = mesh.read_text().replace('wire [N-1:0] take_rx', 'wire flex_take; wire [N-1:0] take_rx')
    rtl = rtl.replace('kind(ep)==SHIFTER && tx_id', '(kind(ep)==SHIFTER || (port==1 && ep==5)) && tx_id')
    rtl = rtl.replace("assign tx_req[c]       = 1'b0;", "assign tx_req[c] = c==5 ? flex_take : 1'b0;")
    rtl = rtl.replace('kind(ID)==SHIFTER) begin: cb', 'kind(ID)==SHIFTER || ID==5) begin: cb')
    rtl = rtl.replace('tile_timer #(', """
      wire [3:0] timer_local;
      wire shift_tick;
      if (c==5) begin: alternate
        serial_lane lane(.clk(clk), .run(run && rst_n), .tick(shift_tick),
          .valid(rd2_valid && take_tx[1][c]), .data(rd2_data[7:0]),
          .strobe(cfg_strobe), .rn(cfg_rn), .addr(cfg_addr), .cfg(cfg_data),
          .timer_local(timer_local), .signals(local_out[c]), .ready(flex_take));
      end else assign local_out[c] = timer_local;
      tile_timer #(""")
    start = rtl.index('tile_timer #(')
    rtl = rtl[:start] + rtl[start:].replace('.locals(local_out[c])',
        '.locals(timer_local), .shift_tick(shift_tick)', 1)
    mesh.write_text(rtl + '\n' + (HERE / 'frontier.sv').read_text())
    for name in ['.venv', 'experiments', 'Makefile']:
        (dest / name).symlink_to(ROOT / name)
    for name in ['test/Makefile', 'test/models', 'test/tb.v', 'test/cocotb_tests',
                 'test/peers', 'tools/precommit_sim.py']:
        src = ROOT / name
        (dest / name).parent.mkdir(exist_ok=True)
        (shutil.copytree if src.is_dir() else shutil.copy)(src, dest / name)


def adapt(cases, dest):
    target = dest / 'compiled'
    shutil.copytree(cases / 'target', target)
    for path in target.glob('combo_sfull*.load.json'):
        source = (cases / (path.name.split('.')[0] + '.spt')).read_text()
        sender = next(line for line in source.splitlines() if line.startswith('shifter u1_sender '))
        obj = json.loads(path.read_text())
        address = 4096 + 328
        assert all(op.get('addr') != address for op in obj['load'])
        # This adapter only models the two framing patterns in the failing set.
        frame = sender.split('frame: ')[1].split('],')[0] + ']'
        modes = {'[0, data(8, lsb_first), 1]': 0b100111,
                 '[0, data(8, lsb_first), even, 1]': 0b101111}
        mode = modes[frame]
        meta = json.loads(path.with_name(path.name.replace('.load.json', '.mesh.json')).read_text())
        assert meta['streams']['u1_send']['port'] == 'reader2'
        vector = path.with_name(path.name.replace('.load.json', '.hex'))
        words = vector.read_text().splitlines()
        # Reader 2 endpoint at bit 7680 + 121 must select the alternate site.
        assert (int(words[243], 16) >> 25) & 15 == 5
        assert int(words[82], 16) & 255 == 0
        words[82] = f'{int(words[82], 16) | mode:08x}'
        vector.write_text('\n'.join(words) + '\n')
        index = next(i for i, op in enumerate(obj['load']) if i and op['addr'] > address)
        obj['load'].insert(index, dict(op='write', addr=address, value=mode))
        ops = obj["load"]
        start = next(i for i, op in enumerate(ops) if op["op"] == "poll") + 1
        # The alternate lane has no shifter parameter registers.
        ops[start:] = [op for i in range(start, len(ops), 4) if ops[i]["value"] != 5
                       for op in ops[i:i + 4]]
        path.write_text(json.dumps(obj, indent=2))


def extra_queue(dest):
    """Give one shifter a four-byte host queue for service latency experiments."""
    tile = dest / 'src/tile_shifter.v'
    src = tile.read_text().replace('parameter BYTE_ONLY = 0', 'parameter BYTE_ONLY = 0, DEEP = 0')
    begin = src.index('  // Two-byte host')
    end = src.index('  always @(posedge clk)\n    if (!run || seen_clear)', begin)
    tile.write_text(src[:begin] + '  generate if (DEEP) begin: deep\n' +
                    (HERE / 'queue4.v.in').read_text() + '  end else begin: shallow\n' +
                    src[begin:end] + '  end endgenerate\n' + src[end:])
    mesh = dest / 'src/mesh.v'
    mesh.write_text(mesh.read_text().replace('.BYTE_ONLY(c != 7)', '.BYTE_ONLY(c != 7), .DEEP(c == 9)'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('cases', type=Path)
    parser.add_argument('--deep', action='store_true')
    args = parser.parse_args()
    overlay(args.directory)
    if args.deep:
        extra_queue(args.directory)
    adapt(args.cases, args.directory)
