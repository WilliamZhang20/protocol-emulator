"""Compare DMA reader implementations in temporary directories, without editing RTL."""
import argparse
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SRC = ROOT / 'src'


def end_pointer(source):
    # length is 11 bits, so a legal nonempty span is strictly shorter than
    # the address space. An exclusive end of 2048 wraps to zero safely.
    for old, new, count in [
            ('next_addr, remaining;', 'next_addr, limit;', 1),
            ('remaining <= 0;', 'limit <= 0;', 2),
            ('remaining <= length;', 'limit <= end_addr[10:0];', 1),
            ('remaining <= remaining - 1\'b1;', '', 1),
            ('remaining != 0', 'next_addr != limit', 1),
            ('remaining == 0', 'next_addr == limit', 1)]:
        if source.count(old) != count:
            raise ValueError(old)
        source = source.replace(old, new)
    return source


def soc(depth):
    source = (SRC/'mesh_soc.v').read_text()
    if source.count('stream_reader #(.DEPTH(2))') != 2:
        raise ValueError('Unexpected reader instances')
    source = source.replace('stream_reader #(.DEPTH(2))', f'stream_reader #(.DEPTH({depth}))')
    for prefix in ('rd', 'rd2'):
        source = re.sub(r'wire\s+\[1:0\](\s+'+prefix+'_queued,)',
                        rf'wire [{depth.bit_length()-1}:0]\1', source)
    return source


def run(args, work):
    result = subprocess.run(args, cwd=work, text=True, stdout=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError(result.stdout[-1000:])
    return result.stdout


def check_chip(work):
    cmd = shlex.split(subprocess.check_output(
        ['make', '-n', 'cascade-check'], cwd=ROOT, text=True))
    for name in ('mesh_soc.v', 'stream_reader.v'):
        if cmd[-1].count('src/' + name) != 1:
            raise ValueError(name)
        cmd[-1] = cmd[-1].replace('src/' + name, str(work / name))
    run(cmd, ROOT)


def measure(work, lib, structural):
    ports = (SRC/'mesh.v').read_text().split('module mesh (', 1)[1].split('\n);', 1)[0]
    (work/'mesh.v').write_text('module mesh (' + ports + """
);
`ifdef STALL
  reg [4:0] t;
  always @(posedge clk) if (!rst_n) t <= 0; else t <= t + 1;
  assign rd_ready = t < 11;
  assign rd2_ready = t > 13;
`else
  assign rd_ready = 1;
  assign rd2_ready = 1;
`endif
  assign wr_valid = 1;
  assign wr2_valid = 1;
  assign wr_data = 16'h55;
  assign wr2_data = 8'haa;
endmodule
""")
    others = [SRC/'stream_bank.v', SRC/'stream_memory.v', SRC/'stream_writer.v']
    files = ['mesh.v', 'mesh_soc.v', 'stream_reader.v', *others,
             *SRC.glob('sram_*.v'), *(ROOT/'test/models').glob('RM_IHPSG13_1P_*_bm_bist.v')]
    reader = (SRC/'stream_reader.v').read_text()
    for depth in (2, 3, 4):
        for mode in ('count', 'end', 'reclaim'):
            if mode == 'reclaim' and depth == 4:
                continue
            (work/'mesh_soc.v').write_text(soc(depth))
            rtl = reader
            if mode == 'end':
                rtl = end_pointer(reader)
            elif mode == 'reclaim':
                # Accept another request when a consumer frees one credit
                # on this same edge. This adds a combinational path.
                if reader.count('&& used < DEPTH') != 1:
                    raise ValueError('Unexpected reader credit check')
                rtl = reader.replace('&& used < DEPTH', '&& (used < DEPTH || pop)')
            (work/'stream_reader.v').write_text(rtl)
            if structural:
                check_chip(work)
            cmd = ['iverilog', '-g2012', '-DFUNCTIONAL', '-o', 'sim']
            expected = {2: 515, 3: 346, 4: 261}[depth]
            if mode == 'reclaim':
                expected = {2: 388, 3: 261}[depth]
            run(cmd + ['-s', 'dma_throughput_tb', f'-Pdma_throughput_tb.READ_CYCLES={expected}',
                       *files, HERE/'dma_throughput_tb.sv'], work)
            cycles = re.findall(r'cycles=(\d+)', run(['vvp', 'sim'], work))
            if len(cycles) != 6:
                raise RuntimeError(cycles)
            run(cmd + ['-DSTALL', '-s', 'reader_data_tb', *files, HERE/'reader_data_tb.sv'], work)
            run(['vvp', 'sim'], work)
            mapped = run(['yosys','-Q','-p',f"""
read_verilog -sv -lib mesh.v {SRC}/sram_wrapper.v
read_verilog -sv -nosynthesis mesh_soc.v stream_reader.v {' '.join(map(str,others))}
synth -top mesh_soc -flatten -noabc
dfflibmap -liberty "{lib}"
abc -liberty "{lib}"
clean
stat -liberty "{lib}"
"""], work)
            area = re.findall(r'Chip area for module .*: ([.\d]+)', mapped)[-1]
            print(mode, depth, area, *cycles, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lib', type=Path)
    parser.add_argument('--structural', action='store_true', help='also run full-chip cascade-check')
    options = parser.parse_args()
    os.environ['PATH'] = str(ROOT/'.tools/oss-cad-suite/bin') + ':' + os.environ['PATH']
    with tempfile.TemporaryDirectory() as tmp:
        measure(Path(tmp), options.lib.resolve(), options.structural)
