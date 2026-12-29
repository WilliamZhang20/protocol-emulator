"""Read fixed chip inputs and authenticate the corresponding host interface."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from architecture.verification.host_load import CONTRACT, BYTES

ROOT = Path(__file__).parent / "vectors"
LUTS = json.loads((ROOT / "luts.json").read_text())


def vector(name):
    return bytes.fromhex(json.loads((ROOT / "array.json").read_text())[name])


@lru_cache(maxsize=4)
def suite(directory):
    result = {}
    for line in (directory / "images.jsonl").read_text().splitlines():
        record = json.loads(line)
        name, meta = record["name"], record["interface"]
        data = bytes.fromhex(record["hex"])
        digest = sha256(data + json.dumps(meta, sort_keys=True).encode()).hexdigest()
        if name in result or len(data) != BYTES or digest != record["sha256"]:
            raise ValueError(f"invalid image {directory}/{name}")
        result[name] = data, meta
    return result


def read(path):
    return suite(path.parent)[path.name.split(".")[0]]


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
