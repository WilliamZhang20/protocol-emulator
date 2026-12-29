"""Wrap a frozen GRID12 test image in host writes for simulation."""

from architecture.mesh.fabric import TILES

CONTRACT = "mesh_3x4_temporal"
REVISION = 7
BYTES = 896


def load_sequence(data, meta):
    if (
        len(data) != BYTES
        or meta.get("contract") != CONTRACT
        or meta.get("layout") != TILES
        or meta.get("revision") != REVISION
    ):
        raise ValueError("invalid GRID12 image")
    mode = 8 if meta.get("narrow") else 0

    def write(addr, value):
        return {"op": "write", "addr": addr, "value": value}

    load = [write(8192, mode | 6)]
    if mode:
        load[0]["link"] = "nibble"
    load.extend(write(4096 + i, x) for i, x in enumerate(data))
    load.extend(
        [write(8192, mode), {"op": "poll", "addr": 8193, "mask": 128, "tries": 16}]
    )
    seq = {
        "format": "spatial.load.v1",
        "contract": CONTRACT,
        "layout": TILES,
        "revision": REVISION,
        "config_bits": 8 * len(data),
        "narrow": bool(mode),
        "load": load,
        "pe_held": [],
        "run": [dict(write(8192, mode | 1), what="run")],
    }
    return seq
