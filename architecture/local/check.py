"""Independent reference checks and black-box chip replay. No compiler dependency."""

import argparse
import subprocess
from itertools import product
from pathlib import Path
from random import Random

from peak import family

from architecture.local.build import HERE, Layout, build, models, options, switches
from architecture.local.memory import MODELS
from architecture.interconnect.fabric import TILES
from architecture.sources import FILES
from architecture.verification.prove import lowered


def exercise(layout):
    py = family.PyFamily()
    rng = Random(123)
    for name, model in models(layout).items():
        step = model(py)

        def call(*values, step=step):
            types = step.input_t.field_dict.values()
            return int(step()(*(t(v) for t, v in zip(types, values))))

        if name == "local_payload":
            for f in range(256):
                for sh in range(8):
                    d, raw = rng.randrange(256), rng.randrange(65536)
                    packed, more, w = rng.randrange(2), rng.randrange(2), rng.randrange(16)
                    tx = int(f"{d:08b}"[::-1], 2) if f & 1 else d
                    parity = sum((tx >> n) & 1 for n in range(8)) % 2 ^ ((f >> 5) & 1)
                    even = (sh & 1) if f & 128 and sh else (f >> 4) & 1
                    if f & 2:
                        frame = (
                            (tx << 6 | (parity or not even) << 5 | 31)
                            if f & 8
                            else (tx << 7 | (parity or not even) << 6 | 63)
                        )
                    else:
                        frame = tx << 8 | (w if packed else (more or bool(f & 16)) << 7)
                    byte = (raw >> (2 if f & 8 else 1 if f & 4 else 0)) & 255
                    if f & 1:
                        byte = int(f"{byte:08b}"[::-1], 2) >> (sh if f & 128 else 0)
                    assert call(d, f, sh, raw, packed, w, more, 0, 0xaa) == frame | byte << 16
        elif name in MODELS:
            check_memory(name, call)
        elif name == "local_hop":
            # Hop state is {write, pending, held packet}. Write is a registered
            # output with no feedback. Include the unreachable overlap state.
            for pending, _write, reset_n, run, valid, hit in product(range(2), repeat=6):
                held = ((4 if hit else 5) << 14) | 0x202
                incoming = (9 << 14) | 0x101
                packet = call(reset_n, run, valid, incoming, held, 4, pending)
                enabled = reset_n and not run
                assert packet >> 19 == (
                    int(enabled and valid) | int(enabled and pending and hit) << 1
                )
                assert packet & 0x7FFFF == (incoming if enabled and valid else held)
            for address in range(2048):
                packet = address << 8 | 0xA5
                for site in (0, 5, 11):
                    assert call(1, 0, 1, packet, 0, site, 0) == (
                        packet | 1 << 19 if address < 768 else 0
                    )
                    assert call(1, 0, 0, 0, packet, site, 1) == packet | (
                        (address // 64 == site) << 20
                    )
                    assert call(0, 0, 1, packet, 0, site, 1) == 0
                    assert call(1, 1, 1, packet, 0, site, 1) == 0
        else:
            size = {
                "local_pad": 14,
                "local_small": 8,
                f"local_pick_{layout.fanin}": layout.fanin,
            }[name]
            for i in range(size):
                for code in range(16 if size < 16 and size != 8 else size):
                    pool = ((1 << i) << 2 | 2) if size == 14 else 1 << i
                    assert call(1 << i, code) == (pool >> code) & 1
    print("PASS PEak Python kernels")


def check_memory(name, call):
    if name == "local_rx_error":
        for row, fault, valid in product(range(8), range(8), range(2)):
            assert call(row, fault, valid) == (valid and bool(row & fault))
    elif name == "local_descriptor":
        for bank, rst, start, active, err, done in product(range(2), repeat=6):
            for base in (0, 1022, 1023, 1024, 2047):
                for length in (0, 1, 2, 1024, 2047):
                    invalid = not (bank * 1024 <= base < base + length <= (bank + 1) * 1024)
                    launch = start and not active and not invalid
                    busy = launch or active and not done
                    finish = (active and done) or (start and not active and invalid)
                    failed = invalid if start and not active else err
                    assert call(rst, bank, start, base, length, active, err, done) == (
                        (launch | busy << 1 | finish << 2 | failed << 3) if rst else 0
                    )
    elif name == "local_row":
        for bank in range(2):
            for site in range(16):
                signals = 1 | 3 << 3 | 6 << 6
                assert call(bank, site, signals) == dict(
                    zip(range(1 + 3 * bank, 13, 4), (9, 19, 38))
                ).get(site, 0)
    elif name == "local_route":
        for i in range(14):
            for selector in range(16):
                assert call(1 << i, selector * 0x111) == (7 if selector in (1, i + 2) else 0)
    elif name == "local_transmit":
        for enabled, run, start, valid, advance in product(range(2), repeat=5):
            for width in (1, 5, 8):
                for pos in range(8):
                    live = enabled and run and valid and not start
                    fire = live and advance
                    pop = fire and (pos + 1 == width or pos == 7)
                    after = 0 if start or not enabled or pop else pos + fire
                    assert call(enabled, run, start, valid, advance, 0xB6, width, pos) == (
                        after | pop << 3 | (live and (0xB6 >> (7 - pos) & 1)) << 4 | live << 5
                    )
    elif name == "local_receive":
        for enabled, run, start, advance, data, ready, full in product(range(2), repeat=7):
            for pos in range(8):
                room = enabled and not start and run and (ready or not full)
                take = room and advance
                after = (pos + take) % 8
                word = (0x5A * 2 + data) if take else 0x5A
                pending = (full and not ready) or (take and pos == 7)
                expected = after | word << 3 | pending << 11 | room << 12
                assert call(enabled, run, start, advance, data, ready, pos, 0x5A, full) == (
                    expected if enabled and not start else 0
                )
    elif name == "local_expose":
        for r, w, p in product((0, 1, 2, 4), repeat=3):
            expected = sum(
                ((7 if r >> i & 1 else 0) | (8 if (w | p) >> i & 1 else 0)) << (4 * i)
                for i in range(3)
            )
            assert call(r, 1, 1, 1, w, 1, p, 1) == expected
    elif name == "local_feed":
        for valid, packed, suffix in product(range(2), repeat=3):
            assert call(valid, 0xAB, packed, suffix, 0x34, 6) == (
                (0x34 if suffix else 0xAB)
                | (6 if packed else 8) << 8
                | (suffix or (valid and not packed)) << 12
            )
    else:
        raise AssertionError(name)


def image(layout, row=1, cross=True):
    # One independent route from corner to logic site 10 and back via site 8.
    # First lane in each direction, codes 1=tap0, 5=straight, 6=first turn.
    result = bytearray(896)

    def route(site, d, code, lane=0):
        index = sum(layout.widths[:d]) + lane
        offset = index // 2
        if TILES[site] == "L":
            offset += 24 if offset >= 6 else 0
        else:
            offset += 10
        result[64 * site + offset] |= code << (4 * (index % 2))

    route(0, 0, 9 if layout.paired else 5)
    if not layout.paired:
        route(1, 0, 5)
    route(3 if layout.paired else 2, 3, 6)
    route(7 if layout.paired else 6, 3, 5)
    route(11 if layout.paired else 10, 1, 6 if layout.paired else 1)
    if not layout.paired:
        route(9, 1, 5)
    route(8, 2, 7 if layout.sparse else 6 + min(layout.h, 2 if layout.stagger else 3))
    route(4, 2, 5)
    result[64 * 10 + 46 : 64 * 10 + 48] = bytes((0, 255))  # LUT0 copies D = input 0
    field = 6 if layout.fanin != 8 else 3
    code = field + 3
    if layout.shared:
        code |= (8 - layout.shared) << (layout.shared * (layout.fanin.bit_length() - 1))
    result[64 * 10 + 24 : 64 * 10 + 30] = code.to_bytes(6, "little")
    # Pin 0 level drives event 0. Two pads consume the northbound lane.
    sel = 6 + layout.h
    drivers = 19 | (5 << 6)
    io = drivers << 40 | sel << 52 | 1 << 58 | sel << 64 | 1 << 70
    result[856:866] = io.to_bytes(10, "little")
    # Two independent SRAM readers send different patterns. The middle row
    # crosses them using real mesh tracks. Other rows loop back locally.
    left = 4 * row
    right = left + 3
    result[852:856] = bytes([left + 1, left + 1, right + 1, right + 1])
    if cross:
        for site in [4] if layout.paired else [4, 5, 6]:
            for lane in (0, 1):
                route(site, 0, 5, lane)
        for site in [7] if layout.paired else [5, 6, 7]:
            for lane in (0, 1):
                route(site, 1, 5, lane)
    for site, code in ((left, 0x891 if cross else 0x671), (right, 0x671 if cross else 0x891)):
        result[64 * site + 36 : 64 * site + 38] = code.to_bytes(2, "little")
    return result


def replay(layout, wd, all_rows=False):
    rtl = wd / "fabric.v"
    files = [Path("src") / f for f in FILES if f != "temporal_grid.v"]
    models = [
        Path("test/models") / f
        for f in ("RM_IHPSG13_1P_core_behavioral_bm_bist.v", "RM_IHPSG13_1P_1024x8_c2_bm_bist.v")
    ]
    (wd / "image").write_text("".join(f"{x:02x}\n" for x in image(layout)))
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-DFUNCTIONAL",
            "-DGRID12",
            "-DGRID12_LOCAL",
            "-DLUT_CASCADE",
            "-s",
            "pins_tb",
            "-o",
            wd / "sim",
            HERE / "pins_tb.sv",
            rtl,
            *files,
            *models,
        ],
        check=True,
    )
    subprocess.run(["vvp", wd / "sim", f"+image={wd}/image"], check=True)
    if all_rows:
        for row in (0, 2):
            data = image(layout, row=row, cross=False)
            (wd / "local.hex").write_text("".join(f"{x:02x}\n" for x in data))
            subprocess.run(["vvp", wd / "sim", f"+image={wd}/local.hex", "+local"], check=True)

        # East page 0 loops the top row back. Page 1 captures a constant
        # high bit from the independent middle-row port on each cycle.
        data = image(layout, row=0, cross=False)
        data[855] = 0x84
        data[7 * 64 + 36 : 7 * 64 + 38] = bytes((0x10, 0x01))
        (wd / "pages.hex").write_text("".join(f"{x:02x}\n" for x in data))
        subprocess.run(["vvp", wd / "sim", f"+image={wd}/pages.hex", "+pages"], check=True)


def check_switches(layout, wd, yosys):
    py = family.PyFamily()
    for name, model in switches(layout).items():
        step = model(py)()
        # Seven binary patterns identify the one-based source for every lane and code.
        for c in range(16):
            code = py.BitVector[96](c * 0x111111111111111111111111)
            observed = [0] * 24
            for bit in range(7):
                pool = sum((((k + 1) >> bit) & 1) << k for k in range(64))
                out = int(step(py.BitVector[64](pool), code))
                for lane in range(24):
                    observed[lane] |= ((out >> lane) & 1) << bit
            for lane, signal in enumerate(observed):
                if lane >= sum(layout.widths):
                    assert signal == 0
                    continue
                d = next(d for d in range(4) if lane in layout.lanes(d))
                idx = c % 8 if layout.sparse and name == "local_switch" else c
                if idx <= 4:
                    assert signal == idx
                elif name == "local_corner":
                    assert (
                        (d == 0 and idx == 15 and signal == 5 + lane)
                        or 45 <= signal <= 60
                        or 61 <= signal <= 64
                        and layout.paired
                        or (d == 3 and 5 + layout.h <= signal < 5 + 2 * layout.h)
                    )
                elif idx == 5:
                    assert signal == 5 + lane
                else:
                    assert (
                        29 <= signal <= 44
                        or layout.paired
                        and 61 <= signal <= 64
                        or (d >= 2 and 5 <= signal < 5 + 2 * layout.h)
                    )
        lowered(family.SMTFamily(), model, name, yosys, wd / "fabric.v", per_bit=True)


def prove(layout, wd, yosys):
    exercise(layout)
    for name, model in models(layout).items():
        lowered(family.SMTFamily(), model, name, yosys, wd / "fabric.v")


def matrix(wd, yosys):
    from architecture.local.sweep import CASES

    parser = options(argparse.ArgumentParser())
    verified = set()
    for name, args in CASES.items():
        layout = Layout(**vars(parser.parse_args(args.split())))
        print("Checking", name, flush=True)
        build(layout, wd / "fabric.v")
        replay(layout, wd)
        check_switches(layout, wd, yosys)
        # Remaining kernels depend only on mux size. Every static wiring variant
        # gets its own full-chip pin replay.
        if layout.fanin not in verified:
            prove(layout, wd, yosys)
            verified.add(layout.fanin)


if __name__ == "__main__":
    parser = options(argparse.ArgumentParser())
    parser.add_argument("--yosys", default="yosys")
    parser.add_argument("--matrix", action="store_true")
    parser.add_argument("--build", type=Path, default=Path("build/local"))
    args = vars(parser.parse_args())
    wd = args.pop("build")
    yosys = args.pop("yosys")
    if args.pop("matrix"):
        matrix(wd, yosys)
    else:
        layout = Layout(**args)
        replay(layout, wd, all_rows=True)
        check_switches(layout, wd, yosys)
        prove(layout, wd, yosys)
