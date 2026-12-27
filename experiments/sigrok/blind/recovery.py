"""Independent Qi peer with period drift, edge jitter and interrupted frames."""

import random

from grade import check_decoder, decode, require
from sim import Host
from vectors import SEED, bits


def packet(value):
    body = bytes([1, value, value ^ 1])
    symbols = "1" * 14
    for byte in body:
        data = bits([byte])[::-1]
        symbols += "0" + data + str(int(data.count("1") % 2 == 0)) + "1"
    return body, symbols + "1"


def recover(index, gates):
    rng = random.Random(f"{SEED}/rx/{index}")
    host = Host("qi_rx")
    host.start()
    host.wait(100)
    body, symbols = packet(rng.randrange(256))
    level = 1
    half = rng.randint(230, 270)
    expected = []

    def send(stream):
        nonlocal level
        level ^= 1
        for bit in stream:
            for _ in range(2 if bit == "1" else 1):
                duration = half * (1 if bit == "1" else 2) + rng.randint(-5, 5)
                host.commands.append(f"{duration} 1 0 {224 + level} 1\n")
                level ^= 1
            expected.append(int(bit))
        host.commands.append(f"1600 1 0 {224 + level} 1\n")

    if index >= 256:
        send("1" * rng.randint(2, 12))
    send(symbols)
    runs = host.capture(0)
    if gates:
        host.compare_gates(runs)
    sampled = [(duration, (pins >> 2) & 1) for duration, pins in runs if pins & 2]
    require(
        sampled == [(1, b) for b in expected], f"bad recovery {half}: {sampled[:12]}"
    )
    check_decoder("qi", decode("qi", host.rate, runs), body)
