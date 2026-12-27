"""Build the 50 MHz stress images separately from the frozen survey."""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from sim import ROOT

from tools.spatial.importer import emit
from tools.spatial.spatial_input import NATIVE

HERE = Path(__file__).parent


def retime(text):
    def scale(match):
        clocks = int(match[1]) * factor
        if not 1 <= clocks <= 65535:
            raise ValueError(f"timer overflow at {clocks} cycles")
        return f"{clocks} cycles"

    clock = re.match(r"clock (\d+) MHz", text)
    factor, remainder = divmod(50, int(clock[1]))
    if remainder:
        raise ValueError("nonintegral clock ratio")
    return re.sub(r"(\d+) cycles", scale, "clock 50 MHz" + text[clock.end() :])


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        work = Path(tmp)
        sources = {p.stem: p.read_text() for p in (HERE / "stress").glob("*.spt")}
        for name in ("am230x", "dali", "miller", "qi", "qi_rx", "sda2506", "wiegand"):
            sources[name] = retime((HERE / "programs" / f"{name}.spt").read_text())
        for name, text in sources.items():
            src = work / f"x_{name}.spt"
            src.write_text(text)
            subprocess.run(
                [os.environ.get("SPATIAL", "spatial"), "build", str(src)], check=True
            )
            options = HERE / "stress" / f"{name}.temporal.json"
            profile = json.loads(options.read_text()) if options.exists() else None
            emit(work / "target" / f"x_{name}.{NATIVE}.hex", work / "mapped", profile)
        (ROOT / "images").mkdir(exist_ok=True)
        for path in (work / "mapped").glob("x_*"):
            path.replace(ROOT / "images" / path.name)


if __name__ == "__main__":
    main()
