from variant import core
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import logic_area

logic_area.yosys, logic_area.lib = sys.argv[1:]
for compact,shared in [(False,False),(False,True),(True,False),(True,True)]:
    a,b = [logic_area.measure(8,4,n,core(compact,shared)) for n in (18,24)]
    print(compact,shared,a,b,a+2*b,flush=True)
