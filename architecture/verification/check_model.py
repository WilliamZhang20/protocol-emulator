"""Check PEak selection and compare packed RTL to the original port traces."""
from pathlib import Path
import random
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT/'experiments/transactions/temporal'
sys.path[:0] = [str(ROOT), str(REF)]
from peak import family
from architecture.sequencer.decode import phase_control
from architecture.serial_pe.datapath import line_step
from architecture.timer_pe.datapath import timer_step
from architecture.verification.instruction_reads import read_demand
from architecture.mesh.pins import LOGIC, TEMPORAL
from architecture.io.gpio import gpio_group
from architecture.mesh.ports import connections, logic_pins, phase_data, services, temporal_pins
from verify import EXAMPLES, cases, inputs, simulate, TOOLS, OUT
from wire_cases import bursts, stress


def check_connections():
    f = family.PyFamily()
    bv = f.BitVector
    cb, data, status = (model(f)() for model in (connections, phase_data, services))
    # Excite one physical track at a time for every packed pair of CBs.
    for code in range(256):
        selected = ((1, 2, 4, 5)[code & 3], (1, 4, 5, 2)[code >> 2 & 3],
                    (7, 8, 9, 12)[code >> 4 & 3], (8, 11, 12, 13)[code >> 6])
        for lane in range(14):
            expected = sum((lane == x) << i for i,x in enumerate(selected))
            assert int(cb(bv[14](1 << lane), bv[8](code))) == expected
        for pc in range(4):
            chosen = code >> (pc*2) & 3
            for source in range(4):
                previous = (pc + 1) % 4
                bits = data(bv[2](pc), bv[8](code), f.Bit(source == 0), bv[3]((1 << source) >> 1),
                            bv[2](previous), f.Bit(1))
                assert int(bits[0]) == (source == chosen)
                assert int(bits[1]) == (source == previous)
                assert int(bits[2:]) == chosen
    group = gpio_group(f)()
    for i in range(16):
        for lane in range(16):
            code = sum(((i+k)%16) << (4*k) for k in range(4))
            expected = sum((lane == (i+k)%16) << k for k in range(4))
            assert int(group(bv[16](1 << lane), bv[16](code))) == expected
    for model,rows in ((logic_pins, LOGIC), (temporal_pins, TEMPORAL)):
        pins = model(f)()
        for i in range(16):
            code = sum(((i+k)%16) << (6*k) for k in range(len(rows)))
            for lane in range(20):
                expected = 0
                for k,row in enumerate(rows):
                    sel = (i+k)%16
                    src = sel+4 if sel >= 12 else row[sel] if sel < len(row) else -1
                    expected |= (lane == src) << k
                assert int(pins(bv[20](1 << lane), bv[6*len(rows)](code))) == expected
    for code in range(64):
        for lane in range(16):
            expected = (lane == (code & 7)) | ((lane == 8 + (code >> 3)) << 1)
            assert int(status(bv[16](1 << lane), bv[6](code))) == expected
    print('PASS sparse connection blocks, service selectors and per-row DIN')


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
    items = [(n, EXAMPLES[n], v) for n, v in cases() if role in ('S', EXAMPLES[n][0])]
    if role != 'T':
        items.extend((n, prog, v) for n, prog, v, _ in [*bursts(inputs), *stress(inputs)])
    OUT.mkdir(parents=True, exist_ok=True)
    # The original PE rejected a SHIFT launch with an unread result.
    # GRID12 captures independently and detects overflow at completion.
    common = [item for item in items if item[0] != 'overrun']
    # The frozen reference names the combined serial and timing datapath F.
    expected = simulate('F' if role=='S' else role, 4, common)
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
        # The independent trace model stores both branch targets in nibbles.
        from program import assemble
        words = assemble('F' if role == 'S' else role, 4, signals, steps)
        code = sum(((w >> 12 << 8) | (w >> 8 & 3) << 6 | (w & 63)) << (20*i)
                   for i,w in enumerate(words)).to_bytes(10,'little')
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
                     .replace('dut(.*)', "dut(.late_din(din),.policy(10'd0),.last(),.capture_word(),.remaining(),.final_high(),.frame_events(),.operand_data(cfg_data),.refill(1'b0),.parked(1'b0),.paging(1'b0),.next_owner(1'b0),.next_full(1'b0),.*)")
                     .replace(',.DEPTH(`DEPTH),.SPLIT(`SPLIT)',''))
    subprocess.run([TOOLS/'iverilog','-g2012','-s','trace_tb',f'-DROLE={"TS".index(role)}',
                    '-o',work/'sim',bench,ROOT/'src/temporal_pe.v', ROOT/'src/config_latch.v',
                    ROOT/'src/config_block.v'],check=True)
    data = subprocess.check_output([TOOLS/'vvp',work/'sim',f'+in={path}'],text=True)
    actual = [[int(x,16) for x in row.split()] for row in data.splitlines()]
    assert len(actual) == len(expected)
    for i, (got, want) in enumerate(zip(actual,expected)):
        assert got == want, (role,i,got,want)
    print(role, len(actual), 'edges agree')


if __name__ == '__main__':
    check_connections()
    check_decode()
    check_datapaths()
    with tempfile.TemporaryDirectory() as tmp:
        for role in 'TS':
            check_traces(Path(tmp),role)
