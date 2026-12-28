"""Independent pin-level production DMA and integrity checks."""

import subprocess
import tempfile
from itertools import product
from pathlib import Path

from peak import family

from architecture.compiler.lower import lower_program
from architecture.compiler.program import Program
from architecture.crc import island
from architecture.crc.temporal import Phase, assemble
from architecture.local import memory
from architecture.local.check import check_memory
from architecture.sources import FILES
from architecture.soc.streams import edge_return
from architecture.verification.check_temporal_crc import prove_pair, table_vectors


def call(model):
    step = model(family.PyFamily())
    types = list(step.input_t.field_dict.values())
    inst = step()
    return lambda *args: int(inst(*(t(v) for t, v in zip(types, args))))


def check():
    edge = call(edge_return)
    for east, selector in product(range(2), range(16)):
        src = (0x147, 0x025, 0x183)
        by_id = {4:src[0], 8:src[1], 12:src[2]} if east else {5:src[1], 9:src[2]}
        assert edge(east, selector, *src) == by_id.get(selector, 0)
    table_vectors()
    prove_pair(table=True)
    for name in ("route", "transmit", "receive"):
        check_memory("local_" + name, call(getattr(memory, name)))
    boundary = call(island.boundary)
    for tx, rx, pages, old_tx, old_rx, pop, full in product(range(2), repeat=7):
        direct = rx and not pages
        expect = (
            tx
            | direct << 1
            | (pop if tx else old_tx) << 2
            | (full if direct else old_rx) << 3
            | (0x35 if direct else 0xA7) << 4
        )
        assert boundary(tx, rx, pages, old_tx, old_rx, 0xA7, pop, full, 0x35) == expect
    length = call(island.local_length)
    for direct, east in product(range(2), repeat=2):
        for base, size in product((0, 1023, 1024, 2047), (0, 1, 2, 1024, 2047)):
            valid = east * 1024 <= base < base + size <= east * 1024 + 1024
            assert length(direct, east, base, size) == (size if valid or not direct else 0)
    take = call(island.take_byte)
    for direct, pop, pack, consume, tail in product(range(2), repeat=5):
        assert take(direct, pop, pack, consume, tail) == (
            pop if direct else consume if pack else pop and not tail
        )
    observe = call(island.observe)
    for rx in range(2):
        state = 0
        for i in range(8):
            valid = int(i == 0)
            step = observe(1, rx, valid, 0x45, valid, valid, 0x82, i == 2, 0, 0, 0, state)
            state, bundle = step & 8191, step >> 13
            assert bundle == (256 | ((0x82 if rx else 0x45) >> (7 - i) & 1) | (i == 7) << 10)
            if i < 7:
                assert observe(1, rx, 1, 0, 0, 1, 0, 0, 0, 0, 0, state) & 4096
        assert observe(0, rx, 1, 0, 0, 1, 0, 0, 0, 0, 0, 8191) == 0
        assert observe(1, rx, 1, 0, 0, 1, 0, 0, 0, 0, 1, 0) == 4096
    for pc, op in enumerate(("xor8", "sum8", "parity", "crc8")):
        program = assemble(*(Phase(op, 0) for _ in range(4)), table=True)
        value = observe(1, 0, 1, 0xA2, 1, 0, 0, 0, program, pc, 0, 0)
        assert value >> 13 == (257 if op == "crc8" else 0x5A2)
        assert observe(1, 0, 1, 1, 0, 0, 0, 0, 8 << (11 * pc), pc, 0, 8191) == 0
    port = call(island.integrity_port)
    for i in range(32):
        for code in range(16):
            pool = 0x96
            bit = ((pool << 2 | 2) >> code) & 1
            value = 0xA8C53FD2
            got = port(1, pool, code * 0x1111111, 0, value | (1 << 34), i, 0)
            assert got == (
                (i + bit) % 32
                | bit * 3 << 5
                | bit * 15 << 13
                | ((value >> (31 - i)) & 1) << 17
                | 1 << 18
            )
    assert port(1, 0, 0, 0, 0, 0, 1) == 1 << 19
    assert port(1, 0, 0, 512, (1 << 34) | 1, 0, 0) == 3 << 18
    assert port(0, 0, 0, 512, (1 << 34) | 1, 0, 1) == 0
    print("PASS PEak DMA ownership, descriptor bounds, tap stalls, switch ports and result index")


def image(receive, mesh, bypass=False):
    """Compile opposite-bank transfers and observe both results at the pins."""
    islands = {}
    sources, logic, pads = {}, {}, []
    io = (256 << 270) if mesh else 0  # fourth unit, event 15, pin 0 qualified high
    for b, (side, peer) in enumerate((("west", "east"), ("east", "west"))):
        cfg = dict(tx_advance=1, rx_capture=peer+".tx_valid", rx_data=peer+".tx_data")
        islands[side] = cfg
        if bypass:
            continue
        phase = dict(op=("crc8", "crc32")[b], success=0, alternate=bool(b), source=int(mesh))
        cfg["crc"] = dict(phases=[phase], observe="write" if receive else "read", shift=1)
        if mesh:
            cfg["crc"].update(data=55, enable=55, end=55)
        sources.setdefault(0, []).extend([side+".crc_data", side+".crc_pending"])
        logic[0] = sum(0xFF00 << (30 * i) for i in range(4))
        drive = (17 + 4*b) | ((19 + 4*b) << 6)
        io |= (drive << 40 | 1 << 58 | 1 << 70) << (80*b)
        pads.extend([(80*b+52,0,2*b), (80*b+64,0,2*b+1)])
    buffers = {key:dict(base=base, bytes=256) for key,base in
               zip(("reader","writer","reader2","writer2"),(0,256,1024,1280))}
    program = Program(sources=sources, logic=logic, pads=pads, io=io, islands=islands)
    data, meta = lower_program(program, dict(fabric={}, dma_buffers=buffers))
    assert meta["dma_buffers"] == buffers and data[852:856] == bytes(4)
    assert int.from_bytes(data[886:896], "little") == io >> 240
    return data


def remainder(data, width, tap):
    value = int.from_bytes(data, "big") << width
    while value.bit_length() > width:
        value ^= ((1 << width) | tap) << (value.bit_length() - width - 1)
    return value


def pins():
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-DGRID12",
                "-DLUT_CASCADE",
                "-DFUNCTIONAL",
                "-s",
                "pins_tb",
                "-o",
                wd / "test",
                "architecture/local/pins_tb.sv",
                *[Path("src") / f for f in FILES],
                *Path("test/models").glob("RM_IHPSG13_1P*.v"),
            ],
            check=True,
        )
        for mode in ("tx", "rx", "mesh", "bypass"):
            receive, mesh, bypass = mode == "rx", mode == "mesh", mode == "bypass"
            (wd / "image").write_text("".join(f"{v:02x}\n" for v in image(receive, mesh, bypass)))
            payload = [bytes.fromhex(x) for x in ("823c1f", "7501fe")]
            if receive:
                payload.reverse()
            expected = [
                tap if mesh else remainder(data, width, tap)
                for data, width, tap in zip(payload, (8, 32), (7, 0x1EDC6F41))
            ]
            subprocess.run(
                [
                    "vvp",
                    wd / "test",
                    f"+image={wd}/image",
                    "+integrity",
                    "+bypass" if bypass else "+check",
                    "+pin_high" if mesh else "+pin_low",
                    f"+west={expected[0]:08x}",
                    f"+east={expected[1]:08x}",
                ],
                check=True,
            )


if __name__ == "__main__":
    check()
    pins()
