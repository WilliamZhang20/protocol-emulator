"""Reproduce full-chip SG13 mappings for each experiment, one variable at a time."""

import argparse
import re
import subprocess
from pathlib import Path

CASES = {
    "paired": "--paired 1 --topology column",
    "sparse": "--sparse 1 --topology column",
    "bypass": "--bypass 1 --topology column",
    "neighbor": "--neighbor 1 --topology column",
    "balanced": "--h 3 --v 4 --topology column --sparse 1",
    "snake": "",
    "row": "--topology row",
    "column": "--topology column",
    "2x2": "--h 2 --v 2",
    "3x3": "--h 3 --v 3",
    "3x4": "--h 3",
    "4x3": "--v 3",
    "5x5": "--h 5 --v 5",
    "6x6": "--h 6 --v 6",
    "wide": "--fanin 32",
    "narrow": "--fanin 8",
    "shared4": "--shared 4",
    "shared6": "--shared 6",
    "more-turns": "--stagger 0",
    "compact": "--h 3 --v 3 --topology column --shared 6",
}


def measure(case, directory, liberty):
    path = directory / case
    path.mkdir(parents=True, exist_ok=True)
    with (path / "mapping.log").open("w") as out:
        subprocess.run(
            [
                "make",
                "local-area",
                f"BUILD_DIR={path}",
                f"LIBERTY={liberty}",
                f"LOCAL_OPTIONS={CASES[case]}",
            ],
            stdout=out,
            stderr=subprocess.STDOUT,
            check=True,
        )
    log = (path / "mapping.log").read_text()
    area = float(re.search(r"Chip area for module .*?: ([\d.]+)", log)[1])
    print(f"{case:14} {area:10.1f}  {CASES[case]}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--liberty", type=Path, required=True)
    parser.add_argument("--directory", type=Path, default=Path("build/local-sweep"))
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    for case in args.cases or CASES:
        measure(case, args.directory, args.liberty)
