"""Reproducible flattened SG13 PE costs. No fabric, macros or pad cells."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
YOSYS = ROOT/'.tools/oss-cad-suite/bin/yosys'


def measure(case, lib, out):
    role, depth = case
    label = f'{role}{depth}'
    index = {'T':0,'S':1,'F':2,'split':2}[role]
    script = f"""
read_liberty -lib -ignore_miss_func {lib}
read_verilog -sv -DSYNTHESIS src/config_latch.v src/config_block.v experiments/transactions/temporal/phase_pe.sv
chparam -set ROLE {index} -set DEPTH {depth} -set SPLIT {int(role=='split')} phase_pe
synth -flatten -top phase_pe -noabc
check -assert
dfflibmap -liberty {lib}
abc -liberty {lib}
stat -liberty {lib}
write_verilog -noattr -noexpr {out/label}.v
"""
    path = out/f'{label}.log'
    with path.open('w') as log:
        subprocess.run([YOSYS, '-p', script], cwd=ROOT, stdout=log,
                       stderr=subprocess.STDOUT, check=True)
    text = path.read_text()
    area = float(re.findall(r'Chip area for module .*?: ([\d.]+)', text)[-1])
    cells = re.findall(r'^\s*(\d+)\s+\S+\s+sg13cmos5l_(\w+)',text.split('Printing statistics.')[-1],re.M)
    return role,depth,round(area,2),sum(int(n) for n,k in cells if k.startswith('dlh')),sum(int(n) for n,k in cells if k.startswith('df'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('liberty',type=Path)
    parser.add_argument('--out',type=Path,default=ROOT/'build/temporal/area')
    args=parser.parse_args()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(4) as workers, (out/'area.csv').open('w') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(('role','depth','area_um2','latches','flops'))
        for row in workers.map(lambda c: measure(c,args.liberty.resolve(),out),
                               [(role,d) for d in (1,2,4,8,16) for role in ('T','S','F','split')]):
            writer.writerow(row)
            print(*row,flush=True)
