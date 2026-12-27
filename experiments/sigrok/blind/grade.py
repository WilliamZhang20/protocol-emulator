"""Independent pin timing and sigrok payload checks."""

import itertools
import os
import re
import subprocess
import tempfile
from pathlib import Path

from vectors import CHANNELS, bits


def require(ok, message):
    if not ok:
        raise ValueError(message)


def edges(runs, mask):
    time = 0
    previous = runs[0][1]
    for duration, value in runs:
        if (value ^ previous) & mask:
            yield time, value & mask
        previous = value
        time += duration


def check_timing(name, runs, expected):
    lengths = [n for n, _ in runs]
    widths = lengths[1:-1]
    if name in ("am230x", "cec", "iec", "wiegand"):
        for _, value in runs:
            enable = (value >> 4 & 1) | (value >> 8 & 2)
            require(not (enable & value), "open drain driven high")
    if name == "am230x":
        require(
            len(widths) == 85 and 750 <= widths[0] <= 25000 and 10 <= widths[1] <= 100,
            "request or framing",
        )
        require(all(50 <= n <= 90 for n in widths[2:4]), "sensor response")
        require(all(45 <= n <= 90 for n in widths[4::2]), "bit low")
        for b, n in zip(bits(expected), widths[5::2]):
            require(65 <= n <= 80 if b == "1" else 20 <= n <= 35, "bit high")
    elif name == "wiegand":
        require(
            len(widths) == 63
            and all(n == 51 for n in widths[::2])
            and all(n == 949 for n in widths[1::2]),
            "pulse spacing",
        )
    elif name == "cec":
        require(len(widths) == 21 and widths[:2] == [3700, 1000], "start or extra edge")
        for i, b in enumerate(f"{expected:08b}11"):
            low = widths[2 + 2 * i]
            require(abs(low - (600 if b == "1" else 1500)) <= 4, "pulse width")
            if i < 9:
                require(abs(low + widths[3 + 2 * i] - 2400) <= 2, "bit period")
        require(lengths[-1] >= 1800, "ACK not released")
    elif name in ("i2s", "sdcard_sd", "sda2506"):
        half = {"i2s": 16, "sdcard_sd": 64, "sda2506": 25}[name]
        clock = list(edges(runs, 1))
        require(
            len(clock) >= 16
            and all(b[0] - a[0] == half for a, b in itertools.pairwise(clock)),
            "clock spacing",
        )
        if name == "sda2506":
            require(
                len(clock) == 16 and len(list(edges(runs, 4))) == 2, "enable window"
            )
        data_mask = 6 if name == "i2s" else 2
        for t, _ in edges(runs, data_mask):
            require(
                (t - clock[0][0]) % (2 * half) in range(half, half + 7),
                "unstable sample",
            )
    elif name == "iec":
        clk = list(edges(runs, 2))
        require(
            len(clk) == 17
            and all(abs(b[0] - a[0] - 40) <= 1 for a, b in itertools.pairwise(clk)),
            "clock",
        )
    elif name == "maple_bus":
        require(all(n % 12 == 0 for n in widths), "lane skew")
    elif name == "dali":
        require(
            all(min(abs(n - 417), abs(n - 834)) <= 3 for n in widths), "Manchester edge"
        )
    elif name == "miller":
        require(
            all(min(abs(n - k) for k in (48, 72, 96)) <= 2 for n in widths),
            "Miller edge",
        )
    elif name == "qi":
        require(set(widths) <= {250, 500}, "biphase interval")


def decode(name, rate, runs):
    decoder = name + "".join(
        f":{key}={i}" for i, key in enumerate(CHANNELS[name].split())
    )
    if name == "miller":
        decoder += ":edge=either:baudrate=208333"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pins.bin"
        path.write_bytes(b"".join(bytes([p & 15]) * n for n, p in runs))
        result = subprocess.run(
            [
                os.getenv("SIGROK_CLI", "sigrok-cli"),
                "-i",
                str(path),
                "-I",
                f"binary:numchannels=4:samplerate={rate}",
                "-P",
                decoder,
            ],
            text=True,
            capture_output=True,
            check=True,
            timeout=10,
        )
        require(not result.stderr.strip(), result.stderr[:160])
        return [line.removeprefix(name + "-1: ") for line in result.stdout.splitlines()]


def check_decoder(name, out, expected):
    text = "\n".join(out)
    require(out and "error" not in text.lower() and "Invalid" not in text, text[-120:])
    if name == "am230x":
        ok = (
            bytes.fromhex("".join(re.findall(r"Byte: 0x(..)", text))) == expected
            and "Checksum: OK" in out
        )
    elif name == "wiegand":
        ok = out[-1] == "32 bits " + bits(expected)
    elif name == "sda2506":
        ok = out[-1] == f"Erase: {expected:02X}"
    elif name == "i2s":
        words = [int(x, 16) for x in re.findall(r"channel: (\w+)", text)]
        ok = words == [0] + [
            int.from_bytes(expected[i : i + 2], "big") for i in range(0, 8, 2)
        ]
    elif name == "miller":
        ok = out[-1].replace(" ", "") == expected
    elif name == "dali":
        ok = out[-1] == f"Reply: {expected}" and out[:9] == list(f"1{expected:08b}")
    elif name == "maple_bus":
        ok = out[-1] == "End pattern" and "".join(
            re.findall(r"Bit: ([01])", text)
        ) == bits(expected)
    elif name == "iec":
        ok = out[0] == f"{expected:02X}"
    elif name == "qi":
        ok = f"Signal Strength: {expected[1]}" in out and "Checksum OK" in out
    elif name == "cec":
        ok = f"0x{expected:02x}" in out and "EOM=Y" in out
    elif name == "sdcard_sd":
        ok = out[:48] == list(bits(expected)) and f"CRC: 0x{expected[-1] >> 1:x}" in out
    else:
        raise ValueError(name)
    require(ok, f"{expected!r} vs {text[-140:]!r}")
