"""Prove, replay and measure isolated temporal integrity organizations."""

import argparse
import random
import subprocess
import tempfile
from pathlib import Path

import z3 as z
from peak import family
from pysmt.shortcuts import Solver

from architecture.crc.temporal import DEPTH, STORE, endpoint, integrity_engine
from architecture.verification.crc_vectors import Phase, assemble
from architecture.peak_lower import lower
from architecture.verification.check_lanes import sd_frame
from architecture.verification.prove import lowered


def reference(op, acc, bus, poly, pairs, alternate=False):
    """Independent integer recurrence, MSB first for wire bits."""
    byte, enables = bus & 255, (bus >> 8) & ((1 << (pairs * 2)) - 1)
    if op == "split16":
        for lane in range(pairs * 2):
            if enables & (1 << lane):
                shift = lane * 16
                old = (acc >> shift) & 65535
                new = crc_bit(old, (byte >> lane) & 1, 16, poly & 65535)
                acc ^= (new ^ old) << shift
        return acc
    if not enables & 1:
        return acc
    if op == "xor8":
        return (acc ^ byte) & 255
    if op == "sum8":
        return (acc + byte) & 255
    if op == "parity":
        return (acc ^ sum((byte >> i) & 1 for i in range(8))) & 1
    width, taps = {
        "crc7": (7, 0x45 if alternate else 9),
        "crc8": (8, 0x31 if alternate else 7),
        "crc16": (16, poly & 65535),
        "crc32": (32, 0x1EDC6F41 if alternate else 0x04C11DB7),
        "custom32": (32, poly),
    }[op]
    return crc_bit(acc, byte & 1, width, taps)


def crc_bit(value, bit, width, taps):
    mask = (1 << width) - 1
    return ((value << 1) & mask) ^ (taps if ((value >> (width - 1)) ^ bit) & 1 else 0)


class Engine:
    def __init__(self, pairs, phases, poly=0x1021, table=False):
        self.pairs = pairs
        self.size = 32 * pairs
        self.poly = poly
        self.phases = phases
        self.table = table
        image = assemble(*phases, table=table)
        self.code = image & ((1 << STORE) - 1)
        self.profile = image >> STORE if table else poly
        self.model = integrity_engine(pairs, table)(family.PyFamily())()
        self.pc = self.acc = self.pending = 0

    def cycle(self, a=0, b=0, ack=False, reset=False, peer=0):
        f = family.PyFamily()
        shift = self.size
        current = self.acc | self.pc << shift | self.pending << (shift + 2)
        bundle = f.BitVector[9 + 2 * self.pairs]
        got = int(
            self.model(
                f.Bit(reset),
                f.Bit(ack),
                f.BitVector[3](peer),
                f.BitVector[STORE](self.code),
                f.BitVector[DEPTH if self.table else 32](self.profile),
                bundle(a),
                bundle(b),
            )
        )
        got = int(self.model.state) | got << (shift + 3)
        phase = self.phases[self.pc]
        failed = self.pending and phase.verify and self.acc != 0
        flags = (
            (self.pending and phase.paired and self.pairs == 1)
            | int(failed) << 1
            | (phase.source if not self.pending else 0) << 2
        )
        if reset:
            self.pc = self.acc = self.pending = flags = 0
        elif self.pending:
            paired = phase.paired and self.pairs == 1
            if ack and (not paired or peer & 3 == 3):
                flags |= 8
                failed = failed or (paired and peer & 4)
                self.pending = 0
                self.pc = phase.failure if failed and phase.failure is not None else phase.success
                if not phase.retain:
                    self.acc = 0
        else:
            bus = (a, b)[phase.source]
            poly = (0x8005 if phase.alternate else 0x1021) if self.table else self.poly
            self.acc = reference(phase.op, self.acc, bus, poly, self.pairs, phase.alternate)
            self.pending = bus >> (8 + 2 * self.pairs)
        expected = self.acc | self.pc << shift | self.pending << (shift + 2) | flags << (shift + 3)
        assert expected == got, (phase, hex(current), hex(expected), hex(got))
        return current | flags << (shift + 3)


def with_crc7(body):
    """Polynomial long division over the 40 covered command or response bits."""
    rem = body << 7
    for bit in reversed(range(7, 47)):
        if rem & (1 << bit):
            rem ^= 0x89 << (bit - 7)
    return (body << 7) | rem


def sd(pairs):
    phases = [
        Phase("crc7", 1),
        Phase("crc7", 2, 0, source=1, verify=True),
        Phase("split16", 0, 3, verify=True, paired=True),
        Phase("xor8", 0),
    ]
    units = [Engine(pairs, phases) for _ in range(2 // pairs)]
    data, tail, checks = sd_frame(random.Random(53).randbytes(512))
    end = 1 << (8 + 2 * pairs)
    mask = 2 * pairs
    command = 0x5100000000
    reply = with_crc7(0x1100000900)
    for error in (-1, 0, 1, 2, 3, 4):
        for unit in units:
            for i in reversed(range(40)):
                unit.cycle(256 | ((command >> i) & 1) | (end if i == 0 else 0))
            assert unit.acc == (with_crc7(command) & 127) and unit.pending
            unit.cycle(ack=True)
            response = reply ^ int(error == -1)
            for i in reversed(range(47)):
                unit.cycle(b=256 | ((response >> i) & 1) | (end if i == 0 else 0))
            unit.cycle(ack=True)
            if error == -1:
                assert unit.pc == 0
                continue
            assert unit.pc == 2
        if error == -1:
            continue
        for k, nibble in enumerate(data + tail):
            if k == 1039 and error:
                nibble ^= 1 << (error - 1)
            for index, unit in enumerate(units):
                bits = (nibble >> (index * mask)) & ((1 << mask) - 1)
                unit.cycle(bits | (((1 << mask) - 1) << 8) | (end if k == 1039 else 0))
                if k == 1023:
                    assert unit.acc == sum(
                        checks[index * mask + j] << (16 * j) for j in range(mask)
                    )
        faults = [bool(u.acc) for u in units]
        if pairs == 1:
            units[0].cycle(ack=True, peer=1)
            units[1].cycle(ack=False, peer=3)
            assert all(u.pending for u in units)
        for index, unit in enumerate(units):
            unit.cycle(ack=True, peer=3 | (faults[-1 - index] << 2))
            assert unit.pc == (3 if error else 0)
            if error:
                unit.cycle(256 | 0x55)
                unit.cycle(256 | 0xAA | end)
                assert unit.acc == 255
                unit.cycle(ack=True)
            assert unit.pc == unit.acc == unit.pending == 0
    print(f"PASS {pairs} pair(s) per PC, CMD17, response branches, SD block and lane faults")


def table_vectors():
    """Long division of a byte string, then consume the remainder for zero residue."""
    payload = b"123456789"
    for width, taps in (
        (7, (9, 0x45)),
        (8, (7, 0x31)),
        (16, (0x1021, 0x8005)),
        (32, (0x04C11DB7, 0x1EDC6F41)),
    ):
        for alternate, tap in enumerate(taps):
            unit = Engine(
                1, [Phase(f"crc{width}", 0, alternate=bool(alternate), verify=True)], table=True
            )
            dividend = int.from_bytes(payload, "big") << width
            divisor = (1 << width) | tap
            while dividend.bit_length() > width:
                dividend ^= divisor << (dividend.bit_length() - width - 1)
            for byte in payload:
                for i in reversed(range(8)):
                    unit.cycle(256 | ((byte >> i) & 1))
            assert unit.acc == dividend
            for i in reversed(range(width)):
                unit.cycle(256 | ((dividend >> i) & 1) | (1024 if i == 0 else 0))
            assert unit.pending and unit.acc == 0
            unit.cycle(ack=True)
            assert not unit.pending
    try:
        assemble(Phase("crc8", 1, retain=True), Phase("crc8", 0, alternate=True), table=True)
    except ValueError:
        pass
    else:
        raise AssertionError("retention across polynomial change")
    print("PASS eight polynomial long divisions and zero residues")


def prove_pair(table=False):
    """In a common verify phase, neither island may retire without the other."""
    f = family.SMTFamily()
    model = endpoint(1, table)(f)()
    code = assemble(
        Phase("split16", 1, 2, verify=True, paired=True), Phase("sum8", 0), Phase("xor8", 0)
    )
    ack = [f.Bit(name=f"ack{i}") for i in range(2)]
    states = [f.BitVector[35](name=f"state{i}") for i in range(2)]

    def step(i, peer):
        return model(
            f.Bit(0),
            ack[i],
            peer,
            f.BitVector[STORE](code),
            f.BitVector[DEPTH](0) if table else f.BitVector[32](0x1021),
            f.BitVector[11](name=f"bus{i}"),
            f.BitVector[11](0),
            states[i],
        )

    local = [step(i, f.BitVector[3](0)) for i in range(2)]
    actual = []
    for i in range(2):
        j = 1 - i
        peer = f.BitVector[3]([local[j][35], ack[j], local[j][36]])
        actual.append(step(i, peer))

    q = [z.BitVec(f"state{i}", 35) for i in range(2)]
    ready = z.And(*[z.And(z.Bool(f"ack{i}"), z.Extract(34, 34, q[i]) == 1) for i in range(2)])
    bad = z.Or(*[z.Extract(31, 0, x) != 0 for x in q])
    target = z.If(ready, z.If(bad, 2, 1), 0)
    solver = z.Solver()
    solver.add(*[z.Extract(33, 32, x) == 0 for x in q])
    with Solver(name="z3") as bridge:
        for i, out in enumerate(actual):
            nxt = bridge.converter.convert(out.value)
            solver.push()
            solver.add(
                z.Or(
                    (z.Extract(38, 38, nxt) == 1) != ready,
                    z.BV2Int(z.Extract(33, 32, nxt)) != target,
                    z.And(
                        z.Extract(34, 34, q[i]) == 1, z.Not(ready), z.Extract(34, 0, nxt) != q[i]
                    ),
                )
            )
            assert solver.check() == z.unsat
            solver.pop()
    print("PASS paired retirement, stalled result stability and fault agreement")


def wrapper(count, profiles, table=False):
    """Only state, serial configuration storage and structural connections."""
    pairs = 2 // count
    bits = 32 * pairs + 3
    width = 9 + 2 * pairs
    assert not table or (count == 2 and profiles == 0)
    module = "table1" if table else f"unit{pairs}"
    storage = STORE * count + (count * DEPTH if table else 32 * profiles)
    ports = ["input clk, reset, load, serial", "output chain"]
    body = [
        f"reg [{storage - 1}:0] cfg;",
        f"always @(posedge clk) if (load) cfg <= {{cfg[{storage - 2}:0],serial}};",
        f"assign chain = cfg[{storage - 1}];",
    ]
    body.extend(f"wire [{bits + 3}:0] d{i};" for i in range(count))
    for i in range(count):
        ports.extend(
            [
                f"input ack{i}",
                f"input [{width - 1}:0] a{i}, b{i}",
                f"output [{bits + 3}:0] status{i}",
            ]
        )
        offset = count * STORE + 32 * (i % profiles) if profiles else 0
        poly = f"cfg[{offset}+:32]" if profiles else "32'h1021"
        if table:
            poly = f"cfg[{count * STORE + i * DEPTH}+:{DEPTH}]"
        j = 1 - i
        peer = f"{{d{j}[{bits + 1}],ack{j},d{j}[{bits}]}}" if count == 2 else "3'b0"
        body.extend(
            [
                f"reg [{bits - 1}:0] q{i};",
                f"{module} u{i}(reset,ack{i},{peer},cfg[{i * STORE}+:{STORE}],{poly},a{i},b{i},q{i},d{i});",
                f"always @(posedge clk) q{i} <= d{i}[{bits - 1}:0];",
                f"assign status{i} = {{d{i}[{bits + 3}:{bits}],q{i}}};",
            ]
        )
    return f"module chip({', '.join(ports)});\n" + "\n".join(body) + "\nendmodule\n"


def replay(work, count, profiles, programs, table=False):
    """Serially configure the synthesis wrapper and compare every cycle before the edge."""
    pairs = 2 // count
    width = 9 + 2 * pairs
    size = 32 * pairs + 7
    polys = [0x1021, 0x1EDC6F41][:profiles]
    units = [
        Engine(pairs, programs[i], polys[i % profiles] if profiles else 0x1021, table)
        for i in range(count)
    ]
    cfg = sum(u.code << (STORE * i) for i, u in enumerate(units))
    cfg |= sum(p << (count * STORE + 32 * i) for i, p in enumerate(polys))
    if table:
        cfg |= sum(u.profile << (count * STORE + DEPTH * i) for i, u in enumerate(units))
    storage = count * STORE + (count * DEPTH if table else 32 * profiles)
    inputs = count * (2 * width + 1)
    outputs = count * size
    args = []
    for i in range(count):
        offset = i * (2 * width + 1)
        args.append(
            f"stim[{offset}],stim[{offset + 1}+:{width}],stim[{offset + 1 + width}+:{width}],out[{size * i}+:{size}]"
        )
    (work / "chip.v").write_text(wrapper(count, profiles, table))
    (work / "replay.sv").write_text(f"""
module replay;
  reg clk=0, reset=1, load=1, serial;
  reg [{inputs - 1}:0] stim=0;
  wire chain;
  wire [{outputs - 1}:0] out;
  reg [{storage - 1}:0] image={storage}'h{cfg:x};
  chip dut(clk,reset,load,serial,chain,{",".join(args)});
  initial begin
    repeat ({storage}) begin
      serial=image[{storage - 1}]; image=image<<1;
      #1 clk=1; #1 clk=0;
    end
    reset=0; load=0;
    while ($fscanf(32'h80000000,"%h",stim)==1) begin
      #1 $display("%h",out);
      clk=1; #1 clk=0;
    end
  end
endmodule
""")
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "replay",
            "table1.v" if table else f"unit{pairs}.v",
            "chip.v",
            "replay.sv",
        ],
        cwd=work,
        check=True,
    )
    rng = random.Random(521)
    trace, expected = [], []
    seen = [set() for _ in units]
    for _ in range(256):
        events = [
            (rng.randrange(1 << width), rng.randrange(1 << width), rng.randrange(2)) for u in units
        ]
        flags = [
            (u.pending and u.phases[u.pc].paired and u.pairs == 1)
            | ack << 1
            | int(u.pending and u.phases[u.pc].verify and u.acc != 0) << 2
            for u, (_, _, ack) in zip(units, events)
        ]
        stimulus = result = 0
        for i, (u, (a, b, ack)) in enumerate(zip(units, events)):
            seen[i].add(u.pc)
            stimulus |= (ack | a << 1 | b << (1 + width)) << (i * (1 + 2 * width))
            result |= u.cycle(a, b, ack, peer=flags[-1 - i]) << (i * size)
        trace.append(f"{stimulus:x}\n")
        expected.append(result)
    got = subprocess.check_output(["vvp", "a.out"], cwd=work, input="".join(trace), text=True)
    assert [int(x, 16) for x in got.splitlines()] == expected
    assert all(len(pcs) == len(u.phases) for pcs, u in zip(seen, units)), seen
    print("PASS registered replay", count, profiles, "table" if table else "legacy", seen)


def registered(work):
    a = [
        Phase("xor8", 1, retain=True),
        Phase("xor8", 2, source=1),
        Phase("sum8", 3),
        Phase("parity", 0, source=1),
    ]
    b = [
        Phase("crc7", 1),
        Phase("custom32", 2, source=1),
        Phase("crc32", 3),
        Phase("crc16", 0, source=1),
    ]
    sync = [Phase("split16", 1, 1, verify=True, paired=True), Phase("crc7", 0, paired=True)]
    replay(work, 1, 0, [a])
    replay(work, 1, 1, [b])
    replay(work, 2, 0, [sync, sync])
    replay(work, 2, 1, [a, b])
    replay(work, 2, 2, [a, b])
    crc = ("crc7", "crc8", "crc16", "crc32")
    programs = [
        [Phase(op, (i + 1) % 4, alternate=bool(i % 2)) for i, op in enumerate(ops)]
        for ops in (crc, reversed(crc))
    ]
    replay(work, 2, 0, programs, table=True)
    split = [Phase("split16", 1, alternate=True, paired=True), Phase("split16", 0, paired=True)]
    replay(work, 2, 0, [split, split], table=True)
    replay(work, 2, 0, [a, programs[1]], table=True)


def measure(work, yosys, liberty):
    (work / "abc.constr").write_text("set_driving_cell sg13cmos5l_buf_1\nset_load 5.0\n")
    for count, profiles, table in (
        (1, 0, False),
        (1, 1, False),
        (2, 0, False),
        (2, 1, False),
        (2, 2, False),
        (2, 0, True),
    ):
        (work / "chip.v").write_text(wrapper(count, profiles, table))
        script = f"""read_liberty -lib -ignore_miss_func {liberty}
read_verilog -sv unit1.v unit2.v table1.v chip.v
hierarchy -check -top chip
synth -flatten -noabc
dfflibmap -liberty {liberty}
design -save mapped
abc -liberty {liberty}
clean
check -assert
stat -liberty {liberty}
design -load mapped
abc -liberty {liberty} -constr abc.constr
"""
        log = subprocess.check_output([yosys, "-p", script], cwd=work, text=True)
        area = next(x.split()[-1] for x in log.splitlines() if "Chip area" in x)
        print(next((x for x in log.splitlines() if "Delay =" in x), "no delay estimate"))
        print(
            f"{count} PCs, {profiles} writable polynomials, table={table}, {count * STORE + (count * DEPTH if table else 32 * profiles)} config bits, {area} um2"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yosys", default="yosys")
    parser.add_argument("--liberty", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for pairs in (1, 2):
            name = f"unit{pairs}"
            lower(endpoint(pairs), name, work / name, scalar=True)
        lower(endpoint(1, True), "table1", work / "table1", scalar=True)
        lowered(
            family.SMTFamily(),
            endpoint(1, True),
            "table1",
            args.yosys,
            work / "table1.v",
            per_bit=True,
        )
        table_vectors()
        prove_pair(table=True)
        prove_pair()
        registered(work)
        for pairs in (1, 2):
            sd(pairs)
        if args.liberty:
            measure(work, args.yosys, args.liberty.resolve())
        for pairs in (1, 2):
            name = f"unit{pairs}"
            lowered(
                family.SMTFamily(),
                endpoint(pairs),
                name,
                args.yosys,
                work / (name + ".v"),
                per_bit=True,
            )
