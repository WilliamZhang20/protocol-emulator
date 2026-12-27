"""Transaction payloads and wire expectations, independent of RTL internals."""

import random
from functools import reduce
from operator import xor

SEED = "23f0546d585ab0db6e00830f1ada5c94784cbce7"
CHANNELS = {
    "am230x": "sda",
    "wiegand": "d0 d1",
    "sda2506": "clk d ce",
    "i2s": "sck ws sd",
    "miller": "data",
    "dali": "dali",
    "maple_bus": "sdcka sdckb",
    "iec": "data clk atn",
    "qi": "qi",
    "cec": "cec",
    "sdcard_sd": "clk cmd",
}


def bits(data):
    return "".join(f"{b:08b}" for b in data)


def packed(stream):
    padded = stream + "1" * (-len(stream) % 8)
    return int(padded, 2).to_bytes(len(padded) // 8, "big")


def parallel(states):
    return tuple(
        packed("".join(str((s >> lane) & 1) for s in states)) for lane in range(2)
    )


def crc7(data):
    reg = 0
    for bit in bits(data):
        feedback = (reg >> 6) ^ int(bit)
        reg = ((reg << 1) & 127) ^ (9 if feedback else 0)
    return reg


def maple(data):
    states = [2] + [0, 2] * 4 + [3]
    for byte in data:
        for i in range(6, -1, -2):
            a, b = (byte >> (i + 1)) & 1, (byte >> i) & 1
            states.extend([1 | a * 2, a * 2, 2 | b, b])
        states.append(1)
    return states + [0, 1, 0, 2, 3]


def vector(name, index):
    rng = random.Random(f"{SEED}/{name}/{index}")
    byte = rng.randrange(256)
    if name == "am230x":
        body = rng.randrange(1001).to_bytes(2, "big") + rng.randrange(801).to_bytes(
            2, "big"
        )
        data = body + bytes([sum(body) % 256])
        return (data,), data, 6000
    if name == "wiegand":
        data = rng.randbytes(4)
        return (data,), data, 39000
    if name == "sda2506":
        return (bytes([int(f"{byte >> 1:07b}"[::-1], 2) * 2 + 1]),), byte >> 1, 800
    if name == "i2s":
        data = rng.randbytes(8)
        return (b"\x00\x00" + data,), data, 2600
    if name == "miller":
        data = "00" + bits(rng.randbytes(3)) + "111110"
        return (packed(data),), data[1:], 1800
    if name == "dali":
        return (bytes([byte]),), byte, 11000
    if name == "maple_bus":
        body = bytes([1, 0x20, 0, 8]) + rng.randbytes(4)
        data = body + bytes([reduce(xor, body)])
        return parallel(maple(data)), data, 3000
    if name == "iec":
        return (bytes([byte]),), byte, 1200
    if name == "qi":
        data = bytes([1, byte, 1 ^ byte])
        wire = (
            "1" * 14
            + "".join(
                "0" + bits([v])[::-1] + str(1 - v.bit_count() % 2) + "1" for v in data
            )
            + "1"
        )
        return (packed(wire),), data, 26000
    if name == "cec":
        header = rng.choice([0x10, 0x40, 0x50, 0x80, 0x04, 0x05, 0x01, 0x08])
        return (bytes([header, 255]),), header, 31000
    if name == "sdcard_sd":
        body = bytes([0x51]) + rng.randbytes(4)
        data = body + bytes([2 * crc7(body) + 1])
        return (body,), data, 6800
    raise ValueError(name)
