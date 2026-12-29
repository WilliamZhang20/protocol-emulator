#!/usr/bin/env python3
"""The pre-commit chip regression: every compiled program of the chip's
contract at the chip's pins, one Verilator process per program in parallel
(the build is shared and made once beforehand: make -C test sim_build/rtl_grid12/Vtop).

Skipped here, still run by CI's test job (`make` in test/, every program in
one process): --skip programs, by default ethernet_tx_coded, whose source
test runs three real 16 ms 10BASE-T link sessions (78% of the serial run's
simulated time).

Both host formats run by default. CHIP_COMPILED selects one directory.

Usage: precommit_sim.py [--jobs N] [--sim verilator] [--skip a,b]
"""
import argparse
import itertools
import concurrent.futures as cf
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEST = ROOT / 'test'
REORG = ROOT / 'architecture/verification/vectors'
DIRS = [Path(os.environ['CHIP_COMPILED'])] if os.environ.get('CHIP_COMPILED') else \
    [REORG / 'compiled_sw', REORG / 'compiled_nibble_sw']


def contract():
    return os.environ.get('CHIP_CONTRACT', 'mesh_3x4_temporal')


def experimental():
    """test_chip.py's EXPERIMENTAL_PROGRAMS: out of the pass-required regression."""
    text = (TEST / 'cocotb_tests/test_chip.py').read_text()
    m = re.search(r"^EXPERIMENTAL_PROGRAMS = \{([^}]*)\}", text, re.M)
    return set(re.findall(r"'([^']+)'", m.group(1))) if m else set()


def run(job, sim, logdir, cpu, *, shared=False):
    d, name = job
    tag = name if d == DIRS[0] else f'{name}.{d.name}'
    results = logdir / f'{tag}.xml'
    log = logdir / f'{tag}.log'
    results.unlink(missing_ok=True)
    env = dict(os.environ, CHIP_PROGRAM=name, CHIP_COMPILED=str(d))
    # Run program-independent pin tests once. Keep both program consumers
    # in every worker, including simultaneous host bit-banging.
    if not shared:
        env['COCOTB_TEST_FILTER'] = r'chip_compiled_programs\|chip_host_bitbang'
    t0 = time.time()
    with open(log, 'w') as f:
        # One CPU each: Verilator's runtime sizes its (here idle) thread pool
        # to the CPUs the process may use, and 16 processes x 192 threads
        # exceed the per-user thread limit.
        p = subprocess.run(['make', '-s', '-C', str(TEST), f'SIM={sim}', f'COCOTB_RESULTS_FILE={results}',
                            f'SIM_CMD_PREFIX=taskset -c {cpu}'],
                           env=env, stdout=f, stderr=subprocess.STDOUT)
    ok = p.returncode == 0 and results.exists() and 'failure' not in results.read_text()
    return tag, ok, time.time() - t0, log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=min(48, len(os.sched_getaffinity(0))))
    ap.add_argument('--sim', default='verilator')
    ap.add_argument('--skip', default='ethernet_tx_coded')
    ap.add_argument('--include-experimental', action='store_true',
                    help='also replay programs outside the reference chip regression')
    a = ap.parse_args()
    skip = set(filter(None, a.skip.split(',')))
    if not a.include_experimental:
        skip |= experimental()
    c = contract()
    names = [(d, n) for d in DIRS for n in sorted({p.name.split('.')[0] for p in d.glob(f'*.{c}.plan.json')})]
    assert names, f'no compiled programs for {c}'
    names = [(d, n) for d, n in names if n not in skip]
    logdir = TEST / 'sim_build' / ('precommit_grid12' if c == 'mesh_3x4_temporal' else 'precommit')
    logdir.mkdir(parents=True, exist_ok=True)
    print(f'{len(names)} programs of {c} ({", ".join(sorted({d.name for d, _ in names}))}) in parallel ({a.jobs} jobs); skipped: {", ".join(sorted(skip)) or "none"}',
          flush=True)
    failed = []
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        cpus = sorted(os.sched_getaffinity(0))
        jobs = [(n, cpus[i % len(cpus)]) for i, n in enumerate(names)]
        # The first program alone: it builds the simulator (sim_build), which
        # the others then share. Building it from every job at once races on
        # Verilator's precompiled header (Vtop__pch.h: "PCH files were found,
        # but they were invalid") and fails them all.
        first = [run(jobs[0][0], a.sim, logdir, jobs[0][1], shared=True)]
        rest = ex.map(lambda j: run(j[0], a.sim, logdir, j[1]), jobs[1:])
        for name, ok, dt, log in itertools.chain(first, rest):
            print(f'  {"PASS" if ok else "FAIL"} {name} ({dt:.0f} s)', flush=True)
            if not ok:
                failed.append((name, log))
    for name, log in failed:
        print(f'--- {name}: {log}')
        lines = log.read_text().splitlines()
        print('\n'.join(l for l in lines if re.search(r'fail|Error|assert', l, re.I))[-3000:])
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
