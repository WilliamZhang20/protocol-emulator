"""Send only unencoded payloads. Check both raw GPIO and independent decoders."""

import argparse
import random
from concurrent.futures import ThreadPoolExecutor
from functools import reduce
from operator import xor

from grade import check_decoder, check_timing, decode, require
from sim import Host
from vectors import SEED, maple


def sensor(index, rng):
    body = rng.randrange(1001).to_bytes(2, "big") + rng.randrange(801).to_bytes(2, "big")
    host = Host("sensor")
    host.start(body)
    host.wait(30)
    if index % 2:
        host.commands.append(f"{rng.randint(5, 740)} 1 0 224 1\n")
        host.wait(400)
    host.commands.append(f"{rng.randint(800, 1800)} 1 0 224 1\n")
    runs = host.capture(6000)
    if index % 2:
        require(len(runs) >= 3 and runs[2] == (400, 15), "accepted short request")
        capture = runs[2:]
    else:
        capture = runs
    expected = body + bytes([sum(body) % 256])
    check_timing("am230x", capture, expected)
    return host, runs, capture, "am230x", expected


def dual(index, rng):
    count = (1, 0, 2, 3, 7, 15)[index % 6]
    body = bytes([count, 32, 0, 8]) + rng.randbytes(4 * count)
    host = Host("dual")
    host.start(body)
    expected = body + bytes([reduce(xor, body)])
    states = maple(expected)
    runs = host.capture(12 * len(states) + 500)
    check_timing("maple_bus", runs, expected)
    require(runs[0][1] == runs[-1][1] == 543, "incorrect idle drive")
    require(all(p >> 4 == 33 for _, p in runs), "lane output enables")
    actual = [p & 3 for n, p in runs[1:-1] for _ in range(n // 12)]
    require(actual == states[:-1], f"lane pattern mismatch, case {index}")
    return host, runs, runs, "maple_bus", expected


def run(index, gates, sigrok):
    for fn in (sensor, dual):
        rng = random.Random(f"{SEED}/integrity/{fn.__name__}/{index}")
        host, runs, capture, name, expected = fn(index, rng)
        if sigrok:
            check_decoder(name, decode(name, host.rate, capture), expected)
        if gates:
            host.compare_gates(runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=320)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--gates", action="store_true")
    parser.add_argument("--sigrok", action="store_true")
    args = parser.parse_args()
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(lambda i: run(i, args.gates, args.sigrok), range(args.count)))
    print(f"PASS {args.count} AM230x and {args.count} Maple Bus packets")
