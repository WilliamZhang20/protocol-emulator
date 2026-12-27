"""Drive the chip solely through the host bus and capture resolved pads."""

import json
import os
import subprocess
from pathlib import Path

ROOT = Path("build/blind")
MODEL = ROOT / "obj/Vtt_um_protocol_emulator"


def image(name, kind):
    return json.loads(
        (ROOT / f"images/{name}.mesh_3x4_temporal.{kind}.json").read_text()
    )


class Host:
    def __init__(self, name):
        self.name = name
        self.commands = []
        self.address = None
        self.record = False
        self.meta = image(name, "mesh")
        self.rate = self.meta["clock_hz"]
        self.load = image(name, "load")
        self.narrow = False
        self.pads = 224 if self.load["narrow"] else 225
        self.wait(6, reset=0)
        self.wait(3)
        for step in self.load["load"]:
            if step["op"] == "poll":
                self.wait(32)
            else:
                self.write(step["addr"], step["value"])
                if step.get("link") == "nibble":
                    self.narrow = True

    def wait(self, cycles, reset=1, data=0, op=0):
        self.commands.append(
            f"{cycles} {reset} {data} {self.pads | op} {int(self.record)}\n"
        )

    def command(self, op, value):
        if self.narrow and value > 15:
            self.command(6, value >> 4)
            value &= 15
        self.wait(4, data=value, op=op * 4 + 2)
        self.wait(3, data=value, op=op * 4)

    def select(self, addr):
        if self.address is None or self.address >> 8 != addr >> 8:
            self.command(1, addr >> 8)
        if self.address != addr:
            self.command(0, addr & 255)
        self.address = addr + 1

    def write(self, addr, value):
        self.select(addr)
        self.command(2, value)

    def start(self, *lanes, record=True):
        descriptors = []
        for name, data in zip(("payload", "control"), lanes):
            port = self.meta["streams"][name]["port"]
            buf = self.meta["dma_buffers"][port]
            assert 0 < len(data) <= buf["bytes"]
            base = buf["base"]
            for i, value in enumerate(data):
                self.write(base + i, value)
            addr = 8192 + {"reader": 2, "reader2": 64}[port]
            for offset, byte in enumerate(
                base.to_bytes(2, "little") + len(data).to_bytes(2, "little")
            ):
                self.write(addr + offset, byte)
            descriptors.append(addr + 4)
        for step in self.load["run"]:
            self.write(step["addr"], step["value"])
        self.record = record
        for addr in descriptors:
            self.write(addr, 0)

    @property
    def recorded_cycles(self):
        return sum(int(s.split()[0]) for s in self.commands if s.endswith(" 1\n"))

    def capture(self, cycles):
        if self.name == "am230x":
            self.wait(30)
            self.commands.append("1000 1 0 224 1\n")
        self.wait(cycles)
        script = "".join(self.commands)
        output = subprocess.check_output([MODEL], input=script, text=True, timeout=180)
        return [
            (int(n), int(pin))
            for n, pin in (line.split() for line in output.splitlines())
        ]

    def compare_gates(self, runs):
        output = subprocess.check_output(
            [ROOT / "gobj/Vtt_um_protocol_emulator"],
            input="".join(self.commands),
            text=True,
            timeout=180,
        )
        if os.environ.get("FOUR_STATE") == "1":
            event = subprocess.check_output(
                ["vvp", "-n", ROOT / "gates"],
                input="".join(self.commands),
                text=True,
                timeout=180,
            )
            samples = "".join(
                line for line in event.splitlines(True) if "$finish called" not in line
            )
            if output != samples:
                raise ValueError("four-state waveform mismatch")
        if output != "".join(f"{n} {p}\n" for n, p in runs):
            raise ValueError("mapped waveform mismatch")
