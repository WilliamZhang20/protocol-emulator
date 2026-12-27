"""Reject missing, failed or repeated trials in a directory of shard logs."""

import argparse
import csv
import hashlib
import sys
from collections import Counter
from pathlib import Path

from run import draw


def audit(files, expected):
    results = Counter()
    for path in files:
        for line in path.read_text().splitlines():
            fields = line.split()
            if len(fields) != 3 or fields[0] != "PASS":
                raise ValueError(f"{path}: {line}")
            results[fields[1], int(fields[2])] += 1
    expected = Counter(expected)
    if results != expected:
        raise ValueError(f"missing {expected - results}, extra {results - expected}")
    return Counter(name for name, _ in results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("logs", type=Path)
    parser.add_argument("--stress", action="store_true")
    args = parser.parse_args()
    root = args.logs
    if args.stress:
        from stress_run import CASES

        counts = CASES
        replays = [("sd", i) for i in range(4)] + [("maple_bus", 0), ("maple_bus", 2)]
        cases = (root / "stress").glob("*.log")
        smoke = (root / "smoke").glob("*.log")
        prefix = "x_"
    else:
        counts = dict.fromkeys(draw(), 320)
        replays = [(name, 0) for name in counts]
        cases = root.glob("[0-9]*.log")
        smoke = root.glob("four-*.log")
        prefix = ""
    cases = audit(
        cases, ((name, i) for name, count in counts.items() for i in range(count))
    )
    smoke = audit(smoke, replays)
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["program", "rtl_and_mapped", "four_state_replay", "image_sha256"])
    for name in counts:
        image = Path(f"build/blind/images/{prefix}{name}.mesh_3x4_temporal.hex")
        out.writerow(
            [
                name,
                cases[name],
                smoke[name],
                hashlib.sha256(image.read_bytes()).hexdigest(),
            ]
        )
