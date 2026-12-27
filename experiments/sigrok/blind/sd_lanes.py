"""Four physical SD input lanes, checked via two SRAMs and two host mailboxes."""

import random

from grade import require
from sim import Host
from vectors import SEED


def read_byte(host, address):
    host.select(address)
    host.command(3, 0)
    host.wait(6)
    host.commands.append("1 1 0 224 2\n")
    host.command(6, 0)
    host.commands.append("1 1 0 224 2\n")


def receive(index, gates):
    rng = random.Random(f"{SEED}/sd/{index}")
    host = Host("sd_4bit_rx")
    for port, offset in [("writer", 8), ("writer2", 0x48)]:
        base = host.meta["dma_buffers"][port]["base"]
        for i, b in enumerate([base & 255, base >> 8, 1, 0, 0]):
            host.write(8192 + offset + i, b)
    host.start(record=False)
    host.wait(20)
    expected = rng.randbytes(4)
    for bit in range(8, -1, -1):
        nibble = sum(((byte >> bit) & 1) << lane for lane, byte in enumerate(expected))
        for edge in (0, 1):
            duration = rng.randint(8, 28)
            if index >= 256 and bit == 4 and edge == 0:
                duration += rng.randint(100, 1000)
            host.commands.append(f"{duration} 1 {nibble << 4} {224 + edge} 0\n")
    host.wait(40)
    for i in range(4):
        stream = host.meta["streams"][f"d{i}"]
        address = (
            8192 + 0x30 + stream["cell"]
            if stream["port"] == "host"
            else host.meta["dma_buffers"][stream["port"]]["base"]
        )
        read_byte(host, address)
    runs = host.capture(0)
    if gates:
        host.compare_gates(runs)
    nibbles = [p for n, p in runs for _ in range(n)]
    received = bytes(lo + 16 * hi for lo, hi in zip(nibbles[::2], nibbles[1::2]))
    require(received == expected, f"{received.hex()} vs {expected.hex()}")
