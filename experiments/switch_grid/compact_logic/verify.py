"""Exhaustive selector check plus differential RTL simulation."""
from itertools import product
import random
import subprocess
import tempfile
from pathlib import Path
from compact import pack, config, translate
from variant import ROOT, core


def check_selectors():
    # Four truth tables return the four bits of the original address.
    # Matching every address proves the selected truth bit for any table.
    for old in product(range(20), repeat=4):
        arg = sum(s << (16+5*i) for i,s in enumerate(old))
        tables = [pack(arg | t) for t in (0xaaaa,0xcccc,0xf0f0,0xff00)]
        codes = [(tables[0] >> (16+4*i)) & 15 for i in range(4)]
        sources = [18 if c==15 else c + 3*(c>=3*i) for i,c in enumerate(codes)]
        assert set(old)-{18,19} <= set(sources)
        for bits in range(16):
            values = {s:(bits>>i)&1 for i,s in enumerate(sources)}
            values.update({18:0,19:1})
            idx = sum(values[s]<<i for i,s in enumerate(sources))
            addr = sum(values[s]<<i for i,s in enumerate(old))
            assert addr == sum(((t>>idx)&1)<<i for i,t in enumerate(tables))
    print('160000 selector tuples passed')


TB = """
module tb;
  bit clk, rst_n, run, hw;
  bit [7:0] in;
  bit [3:0] hdata, hmask;
  bit [343:0] a,b;
  wire [3:0] x,y;
  logic_pe original(clk,rst_n,run,a,in,hw,hdata,hmask,x);
  packed_pe candidate(clk,rst_n,run,b,in,hw,hdata,hmask,y);
  integer fd, count;
  initial begin
    fd = $fopen("vectors","r");
    while ($fscanf(fd,"%h %h",a,b)==2) begin
      for (integer j=0;j<128;j=j+1) begin
        rst_n = j != 0;
        run = j>1 && j!=65;
        {in,hw,hdata,hmask} = 17'($urandom);
        #1 clk = 1;
        #1 clk = 0;
        if (x !== y || original.h !== candidate.h ||
            (!a[343] && original.q !== candidate.q) ||
            (a[343] && original.state !== candidate.state))
          $fatal(1,"Mismatch at vector %0d step %0d",count,j);
      end
      count++;
    end
    if (count == 0) $fatal;
    $display("%0d vectors passed",count);
    $finish;
  end
endmodule
"""


def simulate():
    images = list((ROOT/'experiments/grid_fabric/reorg').glob('compiled*sw/*.hex'))
    assert images
    rng = random.Random(37)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        with (path/'vectors').open('w') as f:
            for p in images:
                x = sum(int(w,16) << (32*i) for i,w in enumerate(p.read_text().split()))
                y = translate(x)
                mask = sum((((1<<width)-1)<<(512*c+start)) for c in range(3) for start,width in [(368,144),(48,144),(312,56)])
                assert (x ^ y) & ~mask == 0
                for c in range(3):
                    print(f'{config(x>>(512*c)):x} {config(y>>(512*c)):x}',file=f)
            for i in range(10000):
                a = rng.getrandbits(320) | ((i%4==0)<<343)
                b = a if a>>343 else sum(pack(a>>(40*k))<<(36*k) for k in range(8))
                print(f'{a:x} {b:x}',file=f)
        (path/'test.sv').write_text(core().replace('module logic_pe','module packed_pe') + TB)
        subprocess.run(['verilator','--binary','--timing','--top','tb','-j','4',
                        str(ROOT/'src/logic_pe.v'),'test.sv'],cwd=path,check=True)
        subprocess.run(['obj_dir/Vtb'],cwd=path,check=True)
        print(len(images),'images checked')


if __name__ == '__main__':
    simulate()
    check_selectors()
