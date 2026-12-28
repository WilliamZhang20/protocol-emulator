"""Drive a Wiegand-26 peer and check the chip's completion and parity pins."""

import argparse
import random
from concurrent.futures import ThreadPoolExecutor

from grade import require
from sim import Host


def pulse_bits(rng, fault):
    data = rng.getrandbits(24)
    left = (data >> 12).bit_count() % 2
    right = 1 ^ ((data & 4095).bit_count() % 2)
    bits = [left, *map(int, f"{data:024b}"), right]
    if fault < 26:
        bits[fault] ^= 1
    if fault == 26:
        bits.pop()
    if fault == 27:
        # Simultaneous falls on a zero bit preserve parity but must still fail.
        bits[bits.index(0)] = 2
    return bits


def trial(index, gates):
    rng = random.Random(0xA125 + index)
    fault = index % 30
    bits = pulse_bits(rng, fault)
    host = Host("wiegand_rx")
    host.start()
    host.wait(30)
    for bit in bits:
        start = host.recorded_cycles
        width = rng.randrange(20, 81)
        host.commands.append(f"{width} 1 0 {(224, 193, 192)[bit]} 1\n")
        host.wait(rng.randrange(200, 1201))
    runs = host.capture(2000)
    verdict = 0 if fault == 26 else 4 | (8 if fault >= 28 else 0)
    t = 0
    for duration, pins in runs:
        require(pins >> 4 == 0xC0, "unexpected output enables")
        for sample in (t, t + duration - 1):
            require(
                pins & 12 == (verdict if sample >= start + 5 else 0),
                f"trial {index}, wrong pin verdict at {sample}",
            )
        t += duration
    if gates:
        host.compare_gates(runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gates", action="store_true")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--count", type=int, default=120)
    args = parser.parse_args()
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(lambda i: trial(i, args.gates), range(args.count)))
    print(f"PASS {args.count} pulse-pair parity trials")
