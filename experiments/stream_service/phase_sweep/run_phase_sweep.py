#!/usr/bin/env python3
"""Run one fixed 32-byte RX2/TX1 pin workload over host-poll phase offsets."""
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
PROGRAM = os.environ.get("PHASE_PROGRAM", "streams_rx2_32_fast14")
OUT = Path(__file__).resolve().parent / PROGRAM
OUT.mkdir(parents=True, exist_ok=True)
PHASES = [0, 20, 40, 60, 80, 100, 120, 140]
base = os.environ.copy()
base.update({
    "CHIP_CONTRACT": "mesh_3x5_sh4tc5_win",
    "CHIP_PROGRAM": PROGRAM,
    "FAST_HOST_RX_POLL": "1",
    "TRACE_HOST_SERVICE": "1",
    "PYTHON_BIN": str(ROOT / ".venv/bin/python"),
})
summary = []
for phase in PHASES:
    env = dict(base, HOST_RX_START_DELAY_CYCLES=str(phase))
    proc = subprocess.run(
        ["make", "-C", "test", "SIM=verilator", f"PYTHON_BIN={ROOT / '.venv/bin/python'}"], cwd=ROOT,
        env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    log_path = OUT / f"phase_{phase:03d}.log"
    log_path.write_text(proc.stdout)
    test_summary = re.findall(r"TESTS=\d+ PASS=\d+ FAIL=\d+ SKIP=\d+", proc.stdout)
    passed = proc.returncode == 0 and bool(test_summary) and "FAIL=0" in test_summary[-1]
    polls = re.findall(r"host-service poll=.*", proc.stdout)
    trace = re.findall(r"(?:host polls=.*; )?RTL SRAM trace cycles=.*", proc.stdout)
    summary.append({
        "phase_cycles": phase,
        "return_code": proc.returncode,
        "passed": passed,
        "test_summary": test_summary[-1] if test_summary else None,
        "poll_lines": len(polls),
        "last_poll": polls[-1] if polls else None,
        "sram_trace": trace[-1] if trace else None,
        "log": str(log_path.relative_to(ROOT)),
    })
    print(json.dumps(summary[-1]))
    if not test_summary:
        raise SystemExit(proc.returncode or 1)
(OUT / "results.json").write_text(json.dumps({
    "description": f"candidate-4 3x5 FIFO; {PROGRAM}; fast host polling; initial host poll delayed after fabric run",
    "program": PROGRAM,
    "phases_cycles": PHASES,
    "results": summary,
}, indent=2) + "\n")
