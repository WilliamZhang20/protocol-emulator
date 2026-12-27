"""Reject missing, failed or repeated trials in a directory of shard logs."""

import argparse
import csv
import hashlib
import sys
from collections import Counter
from pathlib import Path

from run import draw


def audit(files, count):
    results = Counter()
    for path in files:
        for line in path.read_text().splitlines():
            fields = line.split()
            if len(fields) != 3 or fields[0] != "PASS":
                raise ValueError(f"{path}: {line}")
            results[fields[1], int(fields[2])] += 1
    expected = Counter((name, i) for name in draw() for i in range(count))
    if results != expected:
        raise ValueError(f"missing {expected - results}, extra {results - expected}")
    return Counter(name for name, _ in results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("logs", type=Path)
    root = parser.parse_args().logs
    cases = audit(root.glob("[0-9]*.log"), 320)
    smoke = audit(root.glob("four-*.log"), 1)
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["program", "rtl_and_mapped", "four_state_replay", "image_sha256"])
    for name in draw():
        image = Path(f"build/blind/images/{name}.mesh_3x4_temporal.hex")
        out.writerow(
            [
                name,
                cases[name],
                smoke[name],
                hashlib.sha256(image.read_bytes()).hexdigest(),
            ]
        )
