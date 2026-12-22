"""RTL-only router test. Run from the RTL root with CAD tools on PATH.

Replace PEs by tagged sources, exercise configuration through the staged
byte bus and compare all 450 source-list entries, 152 tracks and 12 pad
sinks with the compiler. Each signal has a distinct seven-bit signature.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get('COMPILER', str(ROOT.parent/'protocol-emulator-compiler')))
from fabric_graph import grid15


def tag(graph, image, node):
    driver = graph.resolve(image, node)
    kind, *args = driver
    if kind == 'word':
        return (73, 27, 28)[grid15.STATUS.index(driver)]
    if kind == 'local' and args == [6, 1] and not (image >> (6*512+474) & 1):
        return 73
    if kind == 'const':
        return 127*args[0]
    c, k = args
    return 1 + 4*c + k + (60 if kind == 'edge' else 0)


def vectors(graph):
    tracks = [n for n in graph.nodes if n[0] == 'track']
    for i in range(64):
        edges = [lst[i % len(lst)] for n in tracks for lst in [graph.preds[n]]]
        # Exercise both alias choices for every gate code.
        field = graph.nodes[grid15.GATE]
        image = graph.encode(edges) | ((i % 32) << field.lo) | ((i//32) << (6*512+474))
        pads = []
        for p in range(12):
            sel = (i+p) % 64
            image |= sel << (7968+80*(p//4)+52+6*(p%4))
            if sel == 27 and i < 32:
                pads.append(73)
                continue
            pads.append(127 if sel == 1 else sel-1 if 2 <= sel <= 61 else 0)
        links = [0]*210
        for n in tracks:
            links[14*n[1]+n[2]] = tag(graph, image, n)
        sources = [0]*450
        for c in range(15):
            for e in graph.preds['sink', c, 0]:
                if e.code >= 2:
                    sources[30*c+e.code-2] = tag(graph, image, e.src)
        yield image, links + sources + pads + [tag(graph, image, grid15.GATE)]


BENCH = """
module check;
  reg strobe=0, rn=0;
  reg [10:0] addr;
  reg [7:0] data;
  reg [8847:0] cfg;
  reg [71:0] locals;
  reg avail;
  mesh m(.rd_valid(avail), .cfg_strobe(strobe), .cfg_rn(rn), .cfg_addr(addr), .cfg_data(data));
  wire [672:0] result;
  assign result[209:0] = m.links;
  assign result[672] = m.gate_open;
  assign result[671:660] = m.pad_sources;
  genvar c;
  for (c=0; c<18; c=c+1) if (c!=6) assign m.local_out[c] = locals[4*c +: 4];
  for (c=0; c<15; c=c+1) assign result[210+30*c +: 30] = m.cells_source[c][29:0];
  assign m.crc_result = locals[25:24];
  assign m.tap_match = locals[26];
  assign m.tap_mismatch = locals[27];
  // Unresolved tile instances leave the shifter replies undriven.
  // Give each one a distinct byte and independently controlled requests.
  reg [14:0] rq, tq;
  for (c=0; c<15; c=c+1) if (c==7 || c==9 || c==10 || c==13) begin
    assign m.rx_req[c] = rq[c];
    assign m.tx_req[c] = tq[c];
    assign m.rx_byte[c] = 8'h80+c;
    assign m.rx_err[c] = c%2;
    assign m.rx_eop[c] = (c/2)%2;
  end
  function [14:0] endpoint(input integer id);
    endpoint = (15'b1 << id) & ((1<<7)|(1<<9)|(1<<10)|(1<<13));
  endfunction
  function [9:0] reply(input integer id);
    reply = endpoint(id) ? {id[0],id[1],1'b1,3'b000,id[3:0]} : 0;
  endfunction
  integer i, b, k, fd, a, d, en, j;
  reg [14:0] rx0, rx1, tx0, tx1;
  reg [672:0] expected;
  initial begin
    fd=$fopen("vectors","r");
    #1 rn=1;
    for (i=0; i<64; i=i+1) begin
      if ($fscanf(fd,"%h",cfg)!=1) $fatal;
      addr=411; data=cfg[411*8 +: 8]; #1 strobe=1; #1 strobe=0; #1;
      addr=443; data=cfg[443*8 +: 8]; #1 strobe=1; #1 strobe=0; #1;
      for (addr=996; addr<1106; addr=addr+1) begin
        data=cfg[addr*8 +: 8];
        #1 strobe=1;
        #1 strobe=0;
        #1;
      end
      for (b=0; b<7; b=b+1) begin
        if ($fscanf(fd,"%h",expected)!=1) $fatal;
        avail=(73>>b)&1;
        for (k=0; k<72; k=k+1) locals[k]=((k+1)>>b)&1;
        #1;
        if (result !== expected) $fatal(1,"vector %d bit %d diff %h",i,b,result^expected);
      end
    end
    for (en=0; en<2; en=en+1)
      for (a=0; a<16; a=a+1)
        for (d=0; d<16; d=d+1) begin
          // Test every primary/secondary pair, mirrored on TX.
          cfg[7680+109 +: 17]={en[0],a[3:0],d[3:0],d[3:0],a[3:0]};
          for (addr=973; addr<976; addr=addr+1) begin
            data=cfg[addr*8 +: 8];
            #1 strobe=1;
            #1 strobe=0;
            #1;
          end
          rx0=endpoint(a);
          tx0=endpoint(d);
          rx1=en && a!=d ? endpoint(d) : 0;
          tx1=en && a!=d ? endpoint(a) : 0;
          for (j=0; j<16; j=j+1) begin
            rq=0; tq=0;
            {rq[7],rq[9],rq[10],rq[13]}=j[3:0];
            {tq[13],tq[9],tq[7],tq[10]}=~j[3:0];
            #1;
            if (m.take_rx[0]!==rx0 || m.take_rx[1]!==rx1 ||
                m.take_tx[0]!==tx0 || m.take_tx[1]!==tx1 ||
                m.stream_rx[0]!==reply(a) ||
                m.wr2_data!== (rx1 ? (128+d) : 0) ||
                m.stream_valid[0]!== (|(rq & rx0)) ||
                m.wr2_valid!== (|(rq & rx1)) ||
                m.stream_ready[0]!== (|(tq & tx0)) ||
                m.rd2_ready!== (|(tq & tx1)))
              $fatal(1,"DMA selection primary %d secondary %d enabled %d pattern %d",a,d,en,j);
          end
        end
  end
endmodule
"""


def main():
    graph = grid15.build()
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, 'check.v').write_text(BENCH)
        with Path(tmp, 'vectors').open('w') as f:
            for image, tags in vectors(graph):
                print(f'{image:x}', file=f)
                for b in range(7):
                    value = sum(((v >> b) & 1) << i for i, v in enumerate(tags))
                    print(f'{value:x}', file=f)
        src = Path(os.environ.get('SRC_DIR', ROOT/'src')).resolve()
        files = ['mesh', 'grid_track', 'fabric_tap', 'switch_track_buf', 'config_block', 'config_latch', 'sink_mux']
        subprocess.run(['iverilog', '-g2012', '-i', '-DGRID15', '-s', 'check', '-o', 'sim',
                        'check.v', *(src/(n+'.v') for n in files)], cwd=tmp, check=True)
        subprocess.run(['vvp', 'sim'], cwd=tmp, check=True)
        for flags in ([], ['-DWINDOW_FABRIC']):
            subprocess.run(['iverilog', '-g2012', '-i', *flags, '-s', 'check', '-o', 'legacy',
                            ROOT/'test/word_port_legacy_tb.sv', *(src/(n+'.v') for n in files)],
                           cwd=tmp, check=True)
            subprocess.run(['vvp', 'legacy'], cwd=tmp, check=True)
    print('GRID15 router, sink input lists and pad selectors match the compiler. 8192 DMA checks passed')


if __name__ == '__main__':
    main()
