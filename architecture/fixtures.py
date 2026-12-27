"""Compile GRID12 test plans on demand and check the image and interface digest."""

from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from architecture.compiler.image import CONTRACT
from architecture.compiler.lower import lower_program
from architecture.compiler.program import programs

ROOT = Path(__file__).parent / "fixtures"


@lru_cache(maxsize=3)
def suite(directory):
    return {name: (program, host, digest) for name, program, host, digest in programs(directory / "programs.jsonl")}


def read(path):
    name = path.name.split(".")[0]
    program, host, digest = suite(path.parent)[name]
    data, meta = lower_program(program, host)
    if sha256(data + json.dumps(meta, sort_keys=True).encode()).hexdigest() != digest:
        raise ValueError(f"unexpected GRID12 image or host interface for {path}")
    return data, meta


if __name__ == "__main__":
    for directory, count in (("compiled_sw", 55), ("compiled_nibble_sw", 29), ("regressions", 14)):
        folder = ROOT / directory
        paths = sorted(folder.glob(f"*.{CONTRACT}.plan.json"))
        if len(paths) != count or set(suite(folder)) != {path.name.split(".")[0] for path in paths}:
            raise ValueError(f"{folder}: missing or extra fixture")
        for path in paths:
            read(path)
            if not json.loads(path.read_text())["tests"]:
                raise ValueError(f"missing tests in {path}")
        print(f"PASS {directory} ({count} GRID12 images)")
