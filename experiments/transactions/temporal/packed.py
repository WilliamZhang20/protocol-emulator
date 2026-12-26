"""Emit the concrete paired LUT program for packed.sv."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'architecture/logic'))
from isa import encode, assemble, truth_table

# Inputs rise, SDA, accept, request, unused, clear. Data sinks rotate by k.
def lut(pins, fn, enable='always'):
    return encode(truth_table(fn),pins=pins.split(),enable=enable)

words=[
    lut('in1 in2 in3 in0',lambda a,b,c,d:a,'in0'),
    lut('in1 in4 q0 q1',lambda a,b,c,d:0 if b else c if a else d),
    lut('in1 q3 in3 q4',lambda a,b,c,d:d and not (a or b)),
    lut('q4 q3 in3 in0',lambda a,b,c,d:a if b else d),
    lut('q4 q3 in5 in0',lambda a,b,c,d:1-a if b else c),
]
print(f"`define PACKED 344'h{assemble(words):086x}")
