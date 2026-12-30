"""Optional combinational replacements. Prove the actual exported Verilog before use."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


# Map an emitted module name to a technology-specific SystemVerilog file here.
# PEak remains the reference for every entry.
OVERRIDES = {}


def yosys(root, name, script):
    tool = os.environ.get("YOSYS", "yosys")
    try:
        subprocess.run([tool, "-q", "-p", script], cwd=root, check=True,
                       text=True, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as error:
        raise ValueError(f"{name}: {error.stderr.strip()}") from error


def verified_kernel(name, reference, candidate):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "reference.v").write_text(reference)
        (root / "candidate.sv").write_text(candidate)

        # Export only the selected module, keeping SV syntax out of the source manifest.
        prepare = f"hierarchy -check -top {name}; proc; flatten; check -assert; scc -expect 0"
        yosys(root, name, f"read_verilog -sv -noautowire candidate.sv; {prepare}; "
                          "write_verilog -noattr exported.v")
        script = []
        for file, side in (("reference", "gold"), ("exported", "gate")):
            script.extend([f"read_verilog -sv {file}.v", prepare, f"write_json {side}.json",
                           f"rename {name} {side}", f"design -stash {side}"])
        script.extend(["design -copy-from gold gold", "design -copy-from gate gate",
                       "miter -equiv -flatten gold gate check", "hierarchy -top check",
                       "sat -verify -enable_undef -set-def-inputs -prove trigger 0"])
        yosys(root, name, "; ".join(script))

        # A miter matches by name, but structural callers may connect by position.
        def ports(side):
            design = json.loads((root / f"{side}.json").read_text())
            fields = design["modules"][name]["ports"]
            return [(key, v["direction"], len(v["bits"])) for key, v in fields.items()]

        if ports("gold") != ports("gate"):
            raise ValueError(f"{name}: kernel port order or width changed")
        return (root / "exported.v").read_text().strip()
