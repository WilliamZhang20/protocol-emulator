"""Bounded response checks on a complete post-configuration GRID12 array.

Each constraint names a port or the rx_data history probe, an inclusive
clock interval, a mask and a value. Unspecified inputs remain symbolic. Time zero is a reset edge.
"""
import argparse
import json
from pathlib import Path
import tempfile

import z3 as z

from architecture.verification.formal.array_model import FrozenArray


INPUTS = dict(events=42, seen_clear=1, param_we=1, param_cell=4, param_data=16,
              rx_ready=12, tx_valid=12, tx_data=192)
OUTPUTS = dict(taps=48, seen=48, rx_valid=12, tx_ready=12, fault=12, rx_data=192)


def check(array, image, contract):
    end = contract['deadline']
    if end < 1 or not contract['expect']:
        raise ValueError('empty response window')
    signals = set()
    for key, widths in [('inputs',INPUTS),('expect',OUTPUTS)]:
        for row in contract[key]:
            port, lo, hi, mask, value = row[:5]
            if port not in widths or not (1 <= lo <= hi <= end):
                raise ValueError(f'bad window {row}')
            if not 0 < mask < 1<<widths[port] or value & ~mask:
                raise ValueError(f'bad mask or value {row}')
            if len(row)!=5 and not (key=='expect' and row[5:] in (['once'],['eventually'])):
                raise ValueError(f'bad quantifier {row}')
            signals.add(port)
            if port == 'param_data':
                signals.add('param_cell')
    r = array.specialize(image,sorted(signals | {'run','rst_n'}))
    s = z.Solver()
    for i in range(end+1):
        s.add(r.step(i),r.wire(i,'rst_n')==(i>0),r.wire(i,'run')==(i>0))

    def match(row):
        port, lo, hi, mask, value = row[:5]
        matches = []
        for t in range(lo,hi+1):
            v = r.wire(t,port)
            if port == 'param_data':
                east = r.wire(t, 'param_cell') & 2 != 0
                v = z.If(east, z.Extract(31,16,v), z.Extract(15,0,v))
            matches.append(v==bool(value) if z.is_bool(v) else v & mask == value)
        if row[5:]==['once']:
            return z.PbEq([(item,1) for item in matches],1)
        return z.Or(*matches) if row[5:] else z.And(*matches)

    s.add(*(match(row) for row in contract['inputs']))
    if s.check()!=z.sat:
        raise ValueError('inconsistent environment or unreachable reset sequence')
    goals = [match(row) for row in contract['expect']]
    s.add(z.Not(z.And(*goals)))
    status = s.check()
    if status==z.unsat:
        return
    if status!=z.sat:
        raise RuntimeError(status)
    m = s.model()
    failed = [row for row,g in zip(contract['expect'],goals) if z.is_false(m.eval(g,model_completion=True))]
    trace = [{name:str(m.eval(r.wire(t,name),model_completion=True)) for name in sorted(signals)}
             for t in range(1,end+1)]
    raise AssertionError(dict(failed=failed,trace=trace))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('image',type=Path)
    p.add_argument('contract',type=Path)
    p.add_argument('--yosys',default='yosys')
    args = p.parse_args()
    image = b''.join(bytes.fromhex(w)[::-1] for w in args.image.read_text().split())
    if len(image)!=896:
        p.error('expected an 896-byte GRID12 configuration')
    with tempfile.TemporaryDirectory() as wd:
        check(FrozenArray(args.yosys,wd),image,json.loads(args.contract.read_text()))
    print('PASS bounded array response',args.image.name)
