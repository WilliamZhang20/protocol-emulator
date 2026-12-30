"""Independent oracle and translation validation for aligned receive fields."""
import argparse
import json
from pathlib import Path
import tempfile

import z3 as z

from architecture.verification.formal.prove_capture import rtl
from architecture.verification.formal.prove_frame_stream import StreamProof, certificate


def field(raw, width, lo, order):
    # Source fields are numbered from the low end of the decoded message.
    indices = range(lo + 7, lo - 1, -1)
    if order == 'lsb':
        indices = [width - 1 - i for i in indices]
    return z.Concat(*(z.Extract(i, i, raw) for i in indices))


def solve(solver):
    status = solver.check()
    if status == z.unknown:
        raise RuntimeError(solver.reason_unknown())
    return solver.model() if status == z.sat else None


class Formatter:
    def __init__(self, yosys, wd):
        self.rtl = rtl(yosys, wd, 'temporal_soc', 'temporal_payload', 'raw fmt shift framing result')

    def matches(self, i, width, lo, order):
        actual = z.Extract(23, 16, self.rtl.wire(i, 'result'))
        return actual == field(self.rtl.wire(i, 'raw'), width, lo, order)

    def correct(self, fmt, framing, width, lo, order):
        # A counterexample may use any history, even outside the requested word.
        s = z.Solver()
        s.add(self.rtl.wire(0, 'fmt') == fmt, self.rtl.wire(0, 'framing') == framing,
              z.Not(self.matches(0, width, lo, order)))
        return solve(s) is None

    def oracle(self, width, lo, order):
        # Necessity: every valid one-hot word must work with the same controls.
        # Sufficiency: validate a candidate on an unrestricted symbolic word.
        s = z.Solver()
        fmt = self.rtl.wire(0, 'fmt')
        for i in range(width):
            s.add(self.rtl.wire(i, 'raw') == 1 << i, self.matches(i, width, lo, order))
            for key in ('fmt', 'shift', 'framing'):
                s.add(self.rtl.wire(i, key) == self.rtl.wire(0, key))
        if solve(s) is None:
            return None
        framing = self.rtl.wire(0, 'framing')
        s.add(fmt & 0xf2 == 0, framing & 0xc7 == 0)
        while (candidate := solve(s)) is not None:
            controls = tuple(candidate.eval(v, model_completion=True).as_long() for v in (fmt, framing))
            if self.correct(*controls, width, lo, order):
                return controls
            s.add(z.Or(fmt != controls[0], framing != controls[1]))
        raise RuntimeError('unresolved formatter outside canonical receive modes')


def verify(formatter, base, width, lo, order, **deployment):
    if order not in ('msb', 'lsb') or not 8 <= width <= 16 or not 0 <= lo <= width - 8:
        raise ValueError('invalid field request')
    fmt = formatter.oracle(width, lo, order)
    if not base.with_suffix('.bin').exists():
        if fmt is not None:
            raise AssertionError(f'missed mapping for {base.name}, witness fmt={fmt}')
        return None
    data = certificate(base, width, **deployment)
    if fmt is None or not formatter.correct(data[289], data[273], width, lo, order):
        raise AssertionError(f'wrong emitted format for {base.name}')
    return data


def suite(formatter, folder):
    for width in range(8, 17):
        for lo in range(width - 7):
            for order in ('msb', 'lsb'):
                base = folder / f'{width}-{lo}-{order}'
                if base.with_suffix('.bin').exists() == base.with_suffix('.rejected').exists():
                    raise AssertionError(f'missing or ambiguous compiler verdict for {base.name}')
                image = verify(formatter, base, width, lo, order, clock=0, data=1, rising=False,
                               buffer='data', capacity=1, hz=50000000)
                if image is not None:
                    yield image, width, 0, 1, False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path, help='suite directory or single deployment prefix')
    parser.add_argument('--contract', type=Path, help='independently supplied field request')
    parser.add_argument('--yosys', default='yosys')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as wd:
        formatter = Formatter(args.yosys, wd)
        if args.contract:
            request = json.loads(args.contract.read_text())
            if not args.path.with_suffix('.bin').is_file():
                raise ValueError('missing compiled image')
            image = verify(formatter, args.path, **request)
            checks = [(image, request['width'], request['clock'], request['data'], request['rising'])]
        else:
            checks = list(suite(formatter, args.path))
            print(f'PASS receive formatter iff, {len(checks)} mapped and {90-len(checks)} impossible requests')
        stream = StreamProof(args.yosys, wd)
        for check in checks:
            stream.check(*check)
        print(f'PASS {len(stream.array_keys)} configured receive invariants, GPIOs and DMA bindings')


if __name__ == '__main__':
    main()
