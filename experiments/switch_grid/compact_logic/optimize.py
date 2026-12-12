"""Measure zero-padded actor selectors and mode-dependent register enables."""
from pathlib import Path
import sys
from variant import core
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import logic_area

def padded(text):
    return (text.replace("wire [9:0]  pick   = {in,", "wire [15:0] pick = {6'b0, in,")
            .replace("wire [8:0]  events = {in,", "wire [15:0] events = {7'b0, in,")
            .replace("rows[3:0] < 4'd9 && ", "")
            .replace("rows[9:6] < 4'd9 && ", "")
            .replace("selects[4*j +: 4] < 4'd10 && ", ""))

def hold(text):
    return (text.replace("else if (enables", "else if (!cfg[343] && enables")
            .replace("actor_out[j] <= rst_n", "actor_out[j] <= cfg[343] && rst_n"))

if __name__ == '__main__':
    logic_area.yosys, logic_area.lib = sys.argv[1:]
    for label,text in [('compact',core()),('padded',padded(core())),('hold',hold(core()))]:
        a,b = [logic_area.measure(8,4,n,text) for n in (18,24)]
        print(label,a,b,a+2*b,flush=True)
