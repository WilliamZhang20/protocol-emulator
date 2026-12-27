"""One shard per process. Run from the repository root."""

import argparse
import csv
import hashlib
import random
import subprocess
from pathlib import Path

from grade import check_decoder, check_timing, decode, require
from recovery import recover
from sd_lanes import receive
from sim import Host
from vectors import CHANNELS, SEED, vector


def draw():
    pool = Path(__file__).parents[1] / "pool.csv"
    require(
        hashlib.sha256(pool.read_bytes()).hexdigest()
        == "d24c7f79c0c3e065bf269599028a26d2d56919d51de4fdfc27154123192da139",
        "changed pool",
    )
    rng = random.Random(SEED)
    with pool.open() as f:
        rows = list(csv.DictReader(f))
    names = []
    for kind in ("pulse timing", "clocked", "line coding", "asynchronous"):
        names += rng.sample(
            [
                row["decoder"]
                for row in rows
                if row["candidate"] == "1" and row["classification"] == kind
            ],
            2,
        )
    require(names == list(CHANNELS)[:8], "changed draw")
    return names + ["qi", "cec", "sdcard_sd", "qi_rx", "sd_4bit_rx"]


def trial(name, index, gates):
    if name == "sd_4bit_rx":
        return receive(index, gates)
    if name == "qi_rx":
        return recover(index, gates)
    lanes, expected, cycles = vector(name, index)
    host = Host(name)
    host.start(*lanes)
    if index >= 256:
        # Abort a different transfer, reset the chip, reload and retry.
        victim = Host(name)
        victim.start(*vector(name, index + 320)[0], record=False)
        if name == "am230x":
            victim.commands.append("1000 1 0 224 0\n")
        victim.wait(
            random.Random(f"{name}/{index}").randrange(cycles // 5, cycles * 2 // 3)
        )
        host.commands = victim.commands + host.commands
    runs = host.capture(cycles)
    if gates:
        host.compare_gates(runs)
    check_timing(name, runs, expected)
    check_decoder(name, decode(name, host.rate, runs), expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=1)
    parser.add_argument("--count", type=int, default=320)
    parser.add_argument("--gates", action="store_true")
    parser.add_argument("--only", choices=draw())
    args = parser.parse_args()
    if not (0 <= args.shard < args.shards and 0 < args.count <= 320):
        parser.error("invalid shard or count")
    failed = 0
    names = [args.only] if args.only else draw()
    for n in range(args.shard, len(names) * args.count, args.shards):
        name, i = names[n % len(names)], n // len(names)
        try:
            trial(name, i, args.gates)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            print("FAIL", name, i, repr(exc)[:200], flush=True)
            failed += 1
        else:
            print("PASS", name, i, flush=True)
    raise SystemExit(bool(failed))
