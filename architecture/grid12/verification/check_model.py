"""Check PEak selection and compare packed RTL to the original port traces."""
from pathlib import Path
import random
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
REF = ROOT/'experiments/transactions/temporal'
sys.path[:0] = [str(ROOT), str(REF)]
from peak import family
from architecture.grid12.pe.isa import assemble, Step
from architecture.grid12.pe.control import phase_control
from architecture.grid12.pe.datapath import line_step, timer_step
from architecture.grid12.pe.storage import read_demand
from verify import EXAMPLES, cases, inputs, simulate, TOOLS, OUT
from wire_cases import bursts, stress


def check_decode():
    f = family.PyFamily()
    decoder = phase_control(f)()
    rng = random.Random(1220)
    for _ in range(1024):
        word, events = rng.randrange(1 << 20), rng.randrange(64)
        lines = 2 | events << 2
        flags = sum(((lines >> ((word >> shift) & 7)) & 1) << i
                    for i, shift in enumerate([14, 11, 8]))
        target = (word >> (6 if flags & 4 else 4)) & 3
        expected = flags | target << 3 | 32 << (word & 3) | (word & 12) << 7 | (word >> 17) << 11
        assert int(decoder(f.BitVector[20](word), f.BitVector[6](events))) == expected
    for args in [('T', [], [Step('x','SHIFT')]), ('S', [], [Step('x','CLOCK')]),
                 ('F', [], [Step('x','WAIT',yes='bad')]), ('F', [], [Step('x','WAIT')]*5)]:
        try:
            assemble(*args)
        except ValueError:
            continue
        raise AssertionError(args)


def check_datapaths():
    f = family.PyFamily()
    serial = line_step(f)()
    for v in range(256):
        ones = v & 7
        line, din, tx, rx, enable = bits = [(v >> k) & 1 for k in range(3, 8)]
        got = serial(f.BitVector[3](ones), *map(f.Bit, bits))
        skip = enable and ones == 6
        error = rx and skip and line == din
        data = line == din if rx else tx
        updated = din if rx else line ^ (skip or not tx)
        count = 0 if skip or not data else (ones + 1) & 7
        assert int(got) == (count << 3 | updated << 2 | error << 1 | skip)
    timer = timer_step(f)()
    for phase in (0, 1, 32767, 65534, 65535):
        for period in (0, 1, 2, 3, 32768, 65535):
            mid = phase + period // 2
            for count in {0, 1, 65535, min(mid, 65535), min(mid + 1, 65535)}:
                for correct in (0, 1):
                    raw = phase + (period if count > mid else 0)
                    expected = min(65535, max(1, raw)) if correct else (count - 1) & 65535
                    args = [f.BitVector[16](i) for i in (count, phase, period)]
                    assert int(timer(*args, f.Bit(correct))) == expected
    assert read_demand() == 8
    print('PASS PEak line states, timer boundaries and simultaneous PC transitions')


def check_traces(work, role):
    items = [(n, EXAMPLES[n], v) for n, v in cases() if role in ('F', EXAMPLES[n][0])]
    if role != 'T':
        items.extend((n, prog, v) for n, prog, v, _ in [*bursts(inputs), *stress(inputs)])
    OUT.mkdir(parents=True, exist_ok=True)
    # The original PE rejected a SHIFT launch with an unread result.
    # GRID12 captures independently and detects overflow at completion.
    common = [item for item in items if item[0] != 'overrun']
    expected = simulate(role, 4, common)
    items = common.copy()
    if role != 'T':
        program = next(prog for n, prog, _, _ in stress(inputs) if n == 'overrun')
        for drain in (0, 1):
            trace = [inputs(ev=1, ready=0), inputs(ev=2, sample=1, din=1, ready=0),
                     inputs(ev=1, ready=0), inputs(ev=2, sample=1, din=0, ready=drain)]
            items.append(('capture', program, trace))
            # ready, PC, pulse, active, level, near, serial, data, valid, fault
            expected.extend([[0,0,0,1,0,0,0,0,0,0], [0,0,1,0,0,0,1,1,1,0],
                             [0,0,0,1,0,0,0,1,1,0], [0,0,1,0,0,0,1,1-drain,1,1-drain]])
    vectors = []
    for _, (_, signals, params, steps), trace in items:
        code = assemble(role, signals, steps)
        cfg = dict(enumerate(code))
        for i, value in enumerate(params):
            cfg.update(enumerate(value.to_bytes(2, 'little'), 48+2*i))
        vectors.extend([inputs(0, 0), inputs(run=0)])
        vectors.extend(inputs(run=0, strobe=s, addr=a, data=b)
                       for a, b in cfg.items() for s in (0, 1, 0))
        vectors.extend(trace)
    path = work/'stim'
    path.write_text(''.join(f'{v:016x}\n' for v in vectors))
    bench = work/'trace_tb.sv'
    bench.write_text((REF/'trace_tb.sv').read_text().replace('phase_pe','temporal_pe')
                     .replace(',.DEPTH(`DEPTH),.SPLIT(`SPLIT)',''))
    subprocess.run([TOOLS/'iverilog','-g2012','-s','trace_tb',f'-DROLE={"TSF".index(role)}',
                    '-o',work/'sim',bench,ROOT/'src/temporal_pe.v', ROOT/'src/config_latch.v',
                    ROOT/'src/config_block.v'],check=True)
    data = subprocess.check_output([TOOLS/'vvp',work/'sim',f'+in={path}'],text=True)
    actual = [[int(x,16) for x in row.split()] for row in data.splitlines()]
    assert len(actual) == len(expected)
    for i, (got, want) in enumerate(zip(actual,expected)):
        assert got == want, (role,i,got,want)
    print(role, len(actual), 'edges agree')


if __name__ == '__main__':
    check_decode()
    check_datapaths()
    with tempfile.TemporaryDirectory() as tmp:
        for role in 'TSF':
            check_traces(Path(tmp),role)
