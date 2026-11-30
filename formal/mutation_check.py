"""Check that focused formal targets reject representative RTL defects.

All variants are written to a temporary directory. Repository RTL is read
only; no source file is modified by this script.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Mutation:
    name: str
    target: str
    source: str
    old: str
    new: str
    sources: tuple[str, ...]
    harness: str
    top: str
    engine: str = "smtbmc boolector"


MUTATIONS = (
    Mutation(
        "shifter_rx_bit_order", "fabric_shifter", "fabric_shifter.v",
        "wire [3:0] data_pos = msb_first ? (frame[3:0] - data_pos_raw) : data_pos_raw;",
        "wire [3:0] data_pos = data_pos_raw;",
        ("config_bank.v", "fabric_shifter.v"), "fabric_shifter_properties.sv", "fabric_shifter_properties",
    ),
    Mutation(
        "shifter_burst_end_forgotten", "fabric_shifter", "fabric_shifter.v",
        "!(burst_end_seen || levels[burst[4:0]] || (burst[6] && word_eop));",
        "!(levels[burst[4:0]] || (burst[6] && word_eop));",
        ("config_bank.v", "fabric_shifter.v"), "fabric_shifter_properties.sv", "fabric_shifter_properties",
    ),
    Mutation(
        "shifter_burst_keeps_pre", "fabric_shifter", "fabric_shifter.v",
        "        index     <= pre_n;",
        "        index     <= 5'd0;",
        ("config_bank.v", "fabric_shifter.v"), "fabric_shifter_properties.sv", "fabric_shifter_properties",
    ),
    Mutation(
        "shifter_rx_eop_lost", "fabric_shifter", "fabric_shifter.v",
        "push_eop  <= done && burst_mode;",
        "push_eop  <= 1'b0;",
        ("config_bank.v", "fabric_shifter.v"), "fabric_shifter_properties.sv", "fabric_shifter_properties",
    ),
    Mutation(
        "coder_stuffs_late", "fabric_shifter", "fabric_shifter.v",
        "run_len >= stuff_n",
        "run_len > stuff_n",
        ("config_bank.v", "fabric_shifter.v"), "fabric_shifter_coder_properties.sv",
        "fabric_shifter_coder_properties",
    ),
    Mutation(
        "coder_run_restarts_per_word", "fabric_shifter", "fabric_shifter.v",
        "wire [2:0] run_b   = fresh ?",
        "wire [2:0] run_b   = (start || burst_next) ?",
        ("config_bank.v", "fabric_shifter.v"), "fabric_shifter_coder_properties.sv",
        "fabric_shifter_coder_properties",
    ),
    Mutation(
        "manchester_mid_bit_no_flip", "fabric_shifter", "fabric_shifter.v",
        "      out_r <= !out_r;",
        "      out_r <= out_r;",
        ("config_bank.v", "fabric_shifter.v"), "fabric_shifter_manchester_properties.sv",
        "fabric_shifter_manchester_properties",
    ),
    Mutation(
        "counter_equal_restart", "fabric_counter", "fabric_counter.v",
        "default: next = data == last ? inc : 8'd1;",
        "default: next = data == last ? inc : 8'd0;",
        ("config_bank.v", "fabric_counter.v"), "fabric_counter_properties.sv", "fabric_counter_properties",
    ),
    Mutation(
        "counter_ge_one_cycle_late", "fabric_counter", "fabric_counter.v",
        "ge_r <= value_next >= match_next;",
        "ge_r <= value >= match;",
        ("config_bank.v", "fabric_counter.v"), "fabric_counter_properties.sv", "fabric_counter_properties",
    ),
    Mutation(
        "crc_absorb_gate_ignored", "fabric_crc", "fabric_crc.v",
        "(!gate_cfg[5] || lines[{1'b1, gate_cfg[4:0]}]);",
        "1'b1;",
        ("fabric_crc.v",), "fabric_crc_properties.sv", "fabric_crc_properties",
    ),
    Mutation(
        "crc_feedback_ignores_data", "fabric_crc", "fabric_crc.v",
        "wire feedback = msb ^ data_in;",
        "wire feedback = msb;",
        ("fabric_crc.v",), "fabric_crc_properties.sv", "fabric_crc_properties",
    ),
)


def run_mutation(mutation: Mutation, sby: str, scratch: Path) -> bool:
    sources = []
    for filename in mutation.sources:
        original = (ROOT / "src" / filename).read_text()
        if filename == mutation.source:
            if original.count(mutation.old) != 1:
                raise RuntimeError(f"{mutation.name}: mutation anchor is not unique")
            original = original.replace(mutation.old, mutation.new, 1)
        variant = scratch / mutation.name / filename
        variant.parent.mkdir(parents=True, exist_ok=True)
        variant.write_text(original)
        sources.append(variant)

    harness = ROOT / "formal" / mutation.target / mutation.harness
    config = scratch / mutation.name / "mutation.sby"
    config.write_text(
        "[tasks]\nbmc\n\n[options]\nmode bmc\ndepth 24\n\n"
        f"[engines]\n{mutation.engine}\n\n[script]\n"
        + "\n".join(f"read -formal -sv {source.name}" for source in sources)
        + f"\nread -formal -sv {harness.name}\nprep -top {mutation.top}\n\n"
        "[files]\n"
        + "\n".join(str(source) for source in sources)
        + f"\n{harness}\n"
    )
    try:
        result = subprocess.run(
            [sby, "-f", "-d", str(scratch / mutation.name / "run"), str(config), "bmc"],
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        log = result.stdout + result.stderr
        caught = result.returncode != 0 and "DONE (FAIL" in log
    except subprocess.TimeoutExpired:
        log, caught = "timed out after 600 s", False
    if not caught:
        print(f"{mutation.name}: verification did not reject the mutation")
        print("\n".join(log.splitlines()[-12:]))
    else:
        print(f"{mutation.name}: rejected by {mutation.target} BMC")
    return caught


def main() -> int:
    sby = shutil.which("sby")
    if sby is None:
        raise RuntimeError("sby not found on PATH")
    with tempfile.TemporaryDirectory(prefix="protocol-formal-mutations-") as tmp:
        scratch = Path(tmp)
        results = [run_mutation(mutation, sby, scratch) for mutation in MUTATIONS]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
