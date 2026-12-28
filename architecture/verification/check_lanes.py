"""Compare a nibble CRC bank and byte ingress against independent SD vectors."""

import argparse
import random
import re
import subprocess
import tempfile
from binascii import crc_hqx
from pathlib import Path

import z3 as z
from peak import family

from architecture.crc.lanes import ingress, lanes, overlay
from architecture.peak_lower import lower
from architecture.verification.prove import lowered
from architecture.verification.smt import check


def recurrence():
    f = family.SMTFamily()
    state = f.BitVector[64](name="state")
    data = f.BitVector[4](name="data")
    got = lanes(f)()(f.Bit(name="clear"), f.Bit(name="advance"), data, f.BitVector[16](0x1021), state)
    q, d = z.BitVec("state", 64), z.BitVec("data", 4)
    words = []
    for i in range(4):
        r = z.Extract(16 * i + 15, 16 * i, q)
        bit = z.Extract(15, 15, r) ^ z.Extract(i, i, d)
        update = (r << 1) ^ (z.ZeroExt(15, bit) * 0x1021)
        words.append(z.If(z.Bool("advance"), update, r))
    check(got, z.If(z.Bool("clear"), z.BitVecVal(0, 64), z.Concat(*reversed(words))), "SD remainder")


def check_ingress():
    f = family.SMTFamily()
    take, ready, clear = (f.Bit(name=k) for k in ("take", "ready", "reset"))
    got = ingress(f)()(clear, take, f.BitVector[4](name="nibble"), ready, f.BitVector[15](name="buf"))
    buf, data = z.BitVec("buf", 15), z.BitVec("nibble", 4)
    take, ready, clear = z.Bools("take ready reset")
    half, valid, loss = [z.Extract(i, i, buf) == 1 for i in (12, 13, 14)]
    stalled = z.And(valid, z.Not(ready))
    complete = z.And(half, take)
    high, byte = z.Extract(3, 0, buf), z.Extract(11, 4, buf)
    flags = [z.Or(loss, z.And(stalled, complete)), z.Or(stalled, complete), z.Xor(half, take)]
    expected = z.Concat(
        *(z.If(x, z.BitVecVal(1, 1), z.BitVecVal(0, 1)) for x in flags),
        z.If(z.Or(stalled, z.Not(complete)), byte, z.Concat(high, data)),
        z.If(z.And(take, z.Not(half)), data, high),
    )
    check(got, z.If(clear, z.BitVecVal(0, 15), expected), "packing and backpressure")
    normal, crc, queue = ("normal", 71), ("crc", 64), ("queue", 15)
    args = [f.BitVector[w](name=n) for n, w in (normal, crc, queue)]
    selected = overlay(f)()(f.Bit(name="mode"), *args)
    check(
        selected,
        z.If(
            z.Bool("mode"), z.Concat(z.BitVec(*queue), z.BitVec(*crc)), z.ZeroExt(8, z.BitVec(*normal))
        ),
        "exclusive state ownership",
    )


def sd_frame(block):
    data = [n for byte in block for n in (byte >> 4, byte & 15)]
    checks = []
    for i in range(4):
        stream = int("".join(str(n >> i & 1) for n in data), 2).to_bytes(128, "big")
        checks.append(crc_hqx(stream, 0))
    tail = [sum((c >> bit & 1) << i for i, c in enumerate(checks)) for bit in range(15, -1, -1)]
    return data, tail, checks


def vectors():
    f = family.PyFamily()
    crc, pack = lanes(f)(), ingress(f)()
    b, nib, poly = f.Bit, f.BitVector[4], f.BitVector[16](0x1021)
    rng = random.Random(4701)
    for trial in range(8):
        block = rng.randbytes(512)
        data, tail, checks = sd_frame(block)
        state, buf = f.BitVector[64](0), f.BitVector[15](0)
        output = bytearray()
        for n in data:
            state = crc(b(0), b(1), nib(n), poly, state)
            if rng.randrange(10) == 0:
                assert crc(b(0), b(0), nib(n ^ 15), poly, state) == state
            buf = pack(b(0), b(1), nib(n), b(1), buf)
            if int(buf) & 8192:
                output.append(int(buf) >> 4 & 255)
        assert output == block and not int(buf) & 0x5000
        assert int(state) == sum(c << (16 * i) for i, c in enumerate(checks))
        for error in range(-1, 64):
            residue = state
            for k, n in enumerate(tail):
                corrupt = n ^ (1 << (error % 4) if error // 4 == k else 0)
                residue = crc(b(0), b(1), nib(corrupt), poly, residue)
            assert (int(residue) == 0) == (error == -1)
    for _ in range(4):
        buf = pack(b(0), b(1), nib(0), b(0), buf)
    assert int(buf) & 0x4000
    print("PASS eight 512-byte SD blocks, 512 trailer faults, byte packing and overrun")


def comparison(shared):
    """Use the production register order and checksum RTL in both area runs."""
    rtl = Path("src/temporal_fcs.v").read_text()
    if not shared:
        return rtl
    fields = re.search(r"\{([^{}]+)\}<=next_state;", rtl)
    if not fields:
        raise ValueError("checksum register boundary changed")
    ports = """input wire lane_mode, clear, tick, capture, ready, input wire [3:0] data,
  output wire [7:0] packed_byte, output wire packed_valid, loss, crc_bad,"""
    extra = """
  reg [7:0] extra;
  wire [78:0] current = {extra,REGS};
  wire [78:0] selected;
  wire [63:0] crc;
  wire [14:0] queue;
  lane_step lanes(clear,tick,data,POLY,current[63:0],crc);
  nibble_step ingress(clear,tick & capture,data,ready,current[78:64],queue);
  lane_overlay mode(lane_mode,next_state,crc,queue,selected);
  assign packed_byte=current[75:68];
  assign packed_valid=current[77];
  assign loss=current[78];
  assign crc_bad=|current[63:0];
  always @(posedge clk) {extra,REGS}<=selected;"""
    if (
        rtl.count("module temporal_fcs(") != 1
        or rtl.count("always @(posedge clk)\n    " + fields[0]) != 1
    ):
        raise ValueError("unexpected FCS wrapper")
    rtl = rtl.replace("module temporal_fcs(", "module temporal_fcs(" + ports, 1)
    return rtl.replace(
        "always @(posedge clk)\n    " + fields[0],
        extra.replace("REGS", fields[1]).replace("POLY", shared),
        1,
    )


def replay(work):
    """Exercise the actual shared register boundary, including stalled output."""
    (work / "sample.v").write_text(comparison("16'h1021"))
    (work / "tb.sv").write_text("""
module tb;
  reg clk=0, clear, tick, capture, ready;
  reg [3:0] data;
  wire [7:0] packed_byte;
  wire packed_valid, loss, crc_bad;
  temporal_fcs dut(.clk(clk), .lane_mode(1'b1), .clear(clear), .tick(tick),
      .capture(capture), .ready(ready), .data(data), .packed_byte(packed_byte),
      .packed_valid(packed_valid), .loss(loss), .crc_bad(crc_bad));
  reg [7:0] stimulus;
  initial while ($fscanf(32'h80000000, "%h", stimulus) == 1) begin
    {clear,tick,capture,ready,data}=stimulus;
    #1 clk=1;
    #1 clk=0;
    $display("%h", {loss,crc_bad,packed_valid,packed_byte});
  end
endmodule
""")
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "sample.v",
            "lane_step.v",
            "nibble_step.v",
            "lane_overlay.v",
            "tb.sv",
        ],
        cwd=work,
        check=True,
    )
    rng = random.Random(193)
    for fault in ("clean", "payload", "trailer", "stall"):
        block = bytearray(rng.randbytes(512))
        data, tail, _ = sd_frame(block)
        if fault == "payload":
            data[413] ^= 4
            block[206] ^= 4
        if fault == "trailer":
            tail[-1] ^= 8
        # Clear, then stall briefly with a pending byte. A prolonged stall
        # must preserve the first byte, report loss and keep checking CRC.
        inputs = [0x80]
        for i, n in enumerate(data):
            inputs.append(0x60 | n | (0 if fault == "stall" else 16))
            if i % 5 == 1:
                inputs.extend([0] * rng.randrange(1, 5))
        inputs.extend(0x50 | n for n in tail)
        trace = subprocess.check_output(
            ["vvp", "a.out"], cwd=work, text=True, input="".join(f"{v:x}\n" for v in inputs)
        )
        states = [int(x, 16) for x in trace.splitlines()]
        assert len(states) == len(inputs) and states[0] == 0
        received = bytes(q & 255 for q, i in zip(states, inputs[1:]) if q & 256 and i & 16)
        assert received == (block[:1] if fault == "stall" else block)
        assert bool(states[-1] & 512) == (fault in ("payload", "trailer"))
        assert bool(states[-1] & 1024) == (fault == "stall")
    print("PASS registered FCS overlay, clean block, payload fault, trailer fault and stall")


def measure(work, yosys, liberty):
    # The wrapper only supplies registers, ties off the polynomial and exposes state.
    for label, polynomial, pack in (
        ("fixed", "16'h1021", False),
        ("programmable", "poly", False),
        ("fixed_packed", "16'h1021", True),
    ):
        wrapper = work / "sample.v"
        wrapper.write_text(
            f"""module sample(input clk, clear, tick, capture, ready,
 input [3:0] data, input [15:0] poly, output reg [63:0] q,
 output reg [14:0] fifo);
 wire [63:0] d;
 lane_step crc(clear,tick,data,{polynomial},q,d);
 always @(posedge clk) q<=d;
"""
            + (
                """ wire [14:0] next;
 nibble_step pack(clear,tick & capture,data,ready,fifo,next);
 always @(posedge clk) fifo<=next;
"""
                if pack
                else " always @* fifo=0;\n"
            )
            + "endmodule\n"
        )
        synth(work, yosys, liberty, label, "sample")
    for label, shared in (
        ("production", None),
        ("shared_fixed", "16'h1021"),
        ("shared_programmable", "cfg[15:0]"),
    ):
        wrapper.write_text(comparison(shared))
        synth(work, yosys, liberty, label, "temporal_fcs")


def synth(work, yosys, liberty, label, top):
    cmd = f"""read_liberty -lib -ignore_miss_func {liberty}
read_verilog -sv lane_step.v nibble_step.v lane_overlay.v sample.v
hierarchy -check -top {top}
synth -flatten -noabc
dfflibmap -liberty {liberty}
abc -liberty {liberty}
clean
check -assert
stat -liberty {liberty}"""
    log = subprocess.check_output([yosys, "-p", cmd], cwd=work, text=True)
    print(label, next(line.strip() for line in reversed(log.splitlines()) if "Chip area" in line))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yosys", default="yosys")
    parser.add_argument("--liberty", type=Path)
    args = parser.parse_args()
    recurrence()
    check_ingress()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for model, name in ((lanes, "lane_step"), (ingress, "nibble_step"), (overlay, "lane_overlay")):
            lower(model, name, work / name)
            lowered(family.SMTFamily(), model, name, args.yosys, work / (name + ".v"))
        replay(work)
        if args.liberty:
            measure(work, args.yosys, args.liberty.resolve())
    vectors()
