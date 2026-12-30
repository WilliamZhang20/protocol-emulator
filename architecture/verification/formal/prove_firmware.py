"""Check the host register protocol at the generated page-port and writer boundaries."""
import argparse
import tempfile

import z3 as z

from architecture.verification.formal.prove_capture import rtl
from architecture.verification.formal.prove_state import prove


def bit(word, index):
    return z.Extract(index, index, word) == 1


def focus(port):
    w = lambda name: port.wire(0, name)
    s = z.Solver()
    s.add(w('rst_n'), w('write'))
    result = w('result')
    prove(s, w('offset') == 0x69,
          z.And(bit(result, 0) == w('east'), z.Extract(4, 3, result) == 0),
          'status probe changes focus without selecting a page')
    prove(s, w('offset') == 0x60,
          z.And(bit(result, 0) == w('east'), bit(result, 4) == w('east'),
                bit(result, 3) != w('east')), 'select exactly one island')
    prove(s, z.And(z.UGE(w('offset'), 0x61), z.ULE(w('offset'), 0x65)),
          z.And(bit(result, 0) == w('focus'), bit(result, 4) == w('focus'),
                bit(result, 3) != w('focus')), 'record stays on selected island')


def record(writer):
    # Accepted bus transactions, with no reset, concurrent reader or other writer.
    # The inactive half must stay free through the last byte.
    s = z.Solver()
    site, upper = z.BitVec('site', 4), z.Bool('upper')
    payload = z.BitVec('record', 40)
    for t in range(6):
        w = lambda name: writer.wire(t, name)
        s.add(w('rst_n'), w('running'), w('write'), w('offset') == 0x60 + t,
              z.Not(w('grant')), z.Not(w('start_read')), z.Not(w('bad_range')),
              z.Not(w('done')), bit(w('status'), 0), bit(w('status'), 1) == upper,
              z.Not(bit(w('status'), 2)))
        if t == 0:
            s.add(z.Extract(3, 0, w('data')) == site, z.Not(w('autofill')), z.Not(w('waiting')))
        else:
            prior = writer.wire(t - 1, 'result')
            s.add(w('site') == z.Extract(3, 0, prior), w('index') == z.Extract(6, 4, prior),
                  w('data') == z.Extract(8*t - 1, 8*t - 8, payload))
            for i, name in enumerate(('autofill', 'waiting', 'fault', 'armed'), 7):
                s.add(w(name) == bit(prior, i))
        result = w('result')
        prove(s, True, z.And(z.Extract(14, 11, result) == w('status'),
              *[bit(result, i) == w(name) for i, name in
                enumerate(('autofill', 'waiting', 'fault', 'armed'), 15)]), 'status ABI')
        prove(s, True, z.And(bit(result, 38) == (t != 0), bit(result, 10) == (t < 5),
                              z.Not(bit(result, 9)), z.Extract(6, 4, result) == t % 5),
              f'writer at offset {t}')
        if t:
            addr = z.If(upper, t - 1, t + 4)
            prove(s, True, z.And(z.BV2Int(z.Extract(22, 19, result)) == addr,
                                 z.Extract(28, 25, result) == site,
                                 z.Extract(37, 30, result) == w('data')),
                  f'inactive byte {t}')


def main():
    args = argparse.ArgumentParser()
    args.add_argument('--yosys', default='yosys')
    with tempfile.TemporaryDirectory() as wd:
        yosys = args.parse_args().yosys
        focus(rtl(yosys, wd, 'host_interface', 'temporal_pageport',
                  'rst_n write offset east focus result'))
        record(rtl(yosys, wd, 'host_interface', 'temporal_pagewriter',
                   'rst_n running write offset data status site index autofill waiting fault '
                   'armed grant start_read bad_range done result'))
    print('PASS host register ABI, island isolation and arbitrary five-byte instruction records')


if __name__ == '__main__':
    main()
