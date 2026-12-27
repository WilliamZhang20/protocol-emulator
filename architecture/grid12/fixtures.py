"""Read checked-in GRID12 images without invoking an external compiler."""

import json
from pathlib import Path

ROOT = Path(__file__).parent / "fixtures"


def read(path):
    words = path.read_text().split()
    image = b"".join(int(word, 16).to_bytes(4, "little") for word in words)
    meta = json.loads(path.with_suffix(".mesh.json").read_text())
    if (
        len(image) != 896
        or meta["contract"] != "mesh_3x4_temporal"
        or meta["revision"] != 3
    ):
        raise ValueError(f"wrong GRID12 image format in {path}")
    return image, meta


if __name__ == "__main__":
    from architecture.grid12.compiler.dependencies import check_streams
    from architecture.grid12.interconnect.fabric import TILES

    for suite, count in (
        ("compiled_sw", 55),
        ("compiled_nibble_sw", 29),
        ("regressions", 14),
    ):
        paths = sorted((ROOT / suite).glob("*.mesh_3x4_temporal.hex"))
        if len(paths) != count:
            raise ValueError(f"{suite}: expected {count} images, found {len(paths)}")
        for path in paths:
            data, meta = read(path)
            if (
                meta["layout"] != TILES
                or not json.loads(path.with_suffix(".plan.json").read_text())["tests"]
            ):
                raise ValueError(f"invalid placement or missing tests in {path}")
            check_streams(data, meta["dma_buffers"])
        print(f"PASS {suite} ({count} GRID12 images)")
