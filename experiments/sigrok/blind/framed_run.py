"""Compare raw-byte transmissions with an independent pin and packet oracle."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import reduce
from operator import xor
import random

from grade import check_decoder, decode, require
from sim import Host


def crc8_maxim(body):
    remainder = 0
    for value in body:
        remainder ^= value
        for _ in range(8):
            remainder = (remainder >> 1) ^ (0x8c if remainder & 1 else 0)
    return remainder


def intervals(body, qi, crc):
    trailer = reduce(xor, body) if qi else sum(body) % 256
    if crc:
        trailer = crc8_maxim(body)
    packet = body + bytes([trailer])
    widths = [1, 1] * 14
    for byte in packet:
        bits = [0] + [(byte >> i) & 1 for i in range(8)]
        bits += [int(qi) ^ (byte.bit_count() % 2), 1]
        for bit in bits:
            widths.extend([1, 1] if bit else [2])
    return packet, widths


def run(case, gates, sigrok):
    name, body = case
    qi = name.startswith("qi_")
    host = Host(name)
    half = host.rate // 4000 if qi else 8
    host.start(body)
    expected, widths = intervals(body, qi, name == "crc_raw")
    runs = host.capture((sum(widths) + 32) * half)
    require([n for n, _ in runs[1:-1]] == [n * half for n in widths],
            f"{name} wrong pulse sequence for {body.hex()}")
    require(all(p == 30 + i % 2 for i, (_, p) in enumerate(runs)), "unexpected GPIO drive")
    require(runs[-1][0] >= 20 * half, "missing idle tail")
    if sigrok and qi and len(body) == 2 and body[0] == 1:
        check_decoder("qi", decode("qi", host.rate, runs), expected)
    if gates:
        host.compare_gates(runs)


def cases(quick):
    rng = random.Random(0x123F)
    for value in ([0, 1, 127, 255] if quick else range(256)):
        yield "qi_raw", bytes([1, value])
    yield "crc_raw", b"123456789"
    for name in ("qi_raw", "sum_raw", "crc_raw"):
        for body in (b"\0", b"\xff\x01", b"\xff"*4, b"\x55\xaa\x80"):
            yield name, body
        if not quick:
            for size in range(1, 33):
                yield name, rng.randbytes(size)
    if not quick:
        for value in (0, 1, 127, 255):
            yield "qi_50mhz", bytes([1, value])
        for size in (255, 256, 511, 512, 513, 1024):
            yield "sum_raw", rng.randbytes(size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--gates", action="store_true")
    parser.add_argument("--sigrok", action="store_true")
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    trials = list(cases(args.quick))
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(lambda c: run(c, args.gates, args.sigrok), trials))
    print(f"PASS {len(trials)} raw-byte framed transmissions")
