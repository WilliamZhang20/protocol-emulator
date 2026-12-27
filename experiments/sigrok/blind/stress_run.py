"""Full-rate chip trials including peer faults and concurrent line codes."""

import argparse
import random
import subprocess

from grade import check_decoder, check_timing, decode, require
from peers import capture, cec, channel, level, peripheral, sd, tx
from recovery import packet
from vectors import SEED, bits, packed, vector

CASES = {
    "cec": 12,
    "sd": 110,
    "iec": 12,
    "maple_bus": 12,
    "mixed": 8,
    "qi_rx": 8,
    "qi": 12,
    "am230x": 8,
    "dali": 8,
    "wiegand": 8,
    "miller": 8,
    "sda2506": 8,
}


def receiver(name, index, rng):
    mixed = name == "mixed"
    offset = int(mixed)
    payload = "00" + bits(rng.randbytes(800)) + "111110"
    host = tx(name, *([packed(payload)] if mixed else []))
    body, symbols = packet(rng.randrange(256))
    half = rng.randint(11500, 13500)
    pin = 32 if mixed else 1
    host.wait(200)
    if index % 2:
        # A dropped midpoint and a spurious short edge before reacquisition.
        for n, low in [(2 * half, pin), (300, 0), (half, pin), (90000, 0)]:
            level(host, n, low)
    begin = host.recorded_cycles
    low = pin
    expected = []
    t = begin
    for b in symbols:
        for _ in range(2 if b == "1" else 1):
            duration = half * (1 if b == "1" else 2) + rng.randint(-250, 250)
            level(host, duration, low)
            t += duration
            low ^= pin
        expected.append((t + 5, int(b)))
    level(host, max(80000, len(payload) * 240 + 5000 - t) if mixed else 80000, low)
    runs = capture(host, 0)
    t = 0
    samples = []
    for n, p in runs:
        if t >= begin and p & (2 << offset):
            require(n == 1, "wide recovered strobe")
            samples.append((t, (p >> (2 + offset)) & 1))
        t += n
    require(
        samples == expected,
        f"recovery: {samples[:3]} vs {expected[:3]}, count {len(samples)}",
    )
    recovered = [(n, p >> offset) for n, p in runs]
    check_decoder("qi", decode("qi", host.rate, recovered), body)
    if mixed:
        check_decoder("miller", decode("miller", host.rate, runs), payload[1:])


def scaled(name, index, rng):
    lanes, expected, cycles = vector(name, index)
    factor = 5 if name == "miller" else 50
    if name == "qi" and index % 3:
        wire = list(bits(lanes[0]))
        for i in [23] if index % 3 == 1 else [37, 45]:
            wire[i] = str(1 - int(wire[i]))
        lanes = (packed("".join(wire)),)
    h = tx(name, *lanes)
    if name == "am230x":
        h.record = False
        h.wait(1500)
        h.commands.append(f"{rng.randint(500, 35000)} 1 0 224 0\n")
        h.record = True
        h.wait(3000)
        level(h, rng.randint(47000, 58000), 1)
    runs = capture(h, cycles * factor)
    out = decode(name, h.rate, runs)
    if name == "qi" and index % 3:
        error = "Parity error" if index % 3 == 1 else "Checksum error"
        require(error in out, f"missed {error}: {out[-6:]}")
    else:
        check_decoder(name, out, expected)
    if name == "sda2506":
        require(all(n == 1250 for n, p in channel(runs, 1)[1:-1]), "SDA clock")
    elif name == "wiegand":
        widths = [n for n, p in runs[1:-1]]
        require(widths == [2501, 47499] * 31 + [2501], "Wiegand pulse timing")
    else:
        check_timing(name, [(round(n / factor), p) for n, p in runs], expected)


def trial(name, i):
    rng = random.Random(f"{SEED}/stress/{name}/{i}")
    if name in ("cec", "sd"):
        return (cec if name == "cec" else sd)(i, rng)
    if name in ("iec", "maple_bus"):
        return peripheral(name, i, rng)
    if name in ("mixed", "qi_rx"):
        return receiver(name, i, rng)
    scaled(name, i, rng)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=CASES)
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=1)
    args = parser.parse_args()
    tests = [
        (n, i)
        for n, count in CASES.items()
        if not args.only or args.only == n
        for i in range(count)
    ]
    if not 0 <= args.shard < args.shards <= len(tests):
        parser.error("invalid shard")
    failed = False
    for name, index in tests[args.shard :: args.shards]:
        try:
            trial(name, index)
            print("PASS", name, index, flush=True)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            failed = True
            print("FAIL", name, index, repr(exc)[:180], flush=True)
    raise SystemExit(failed)
