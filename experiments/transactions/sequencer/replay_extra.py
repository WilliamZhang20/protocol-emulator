"""Exercise the two short experimental cases and both long Ethernet cases."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys

from uniform import ROOT


def replay(chip, short):
    if ROOT/'build' not in chip.resolve().parents:
        raise ValueError('expected a generated chip under build/')
    os.environ.pop('CHIP_COMPILED', None)
    os.environ.pop('CHIP_CONTRACT', None)
    sys.path.insert(0, str(chip.resolve()/'tools'))
    import precommit_sim as sim

    logdir = sim.TEST/'sim_build/precommit'
    if not logdir.is_dir():
        raise ValueError('run the standard precommit replay first to build the simulator')
    names = sim.experimental()
    if not short:
        names.add('ethernet_tx_coded')
    cases = [(d,name) for d in sim.DIRS for name in sorted(names)
             if (d/f'{name}.{sim.contract()}.plan.json').is_file()]
    if {name for _,name in cases} != names:
        raise ValueError('missing extra cases')
    cpus = sorted(os.sched_getaffinity(0))

    def run(index):
        tag, passed, elapsed, log = sim.run(cases[index], 'verilator', logdir,
                                            cpus[index % len(cpus)])
        print(tag, 'PASS' if passed else log, f'{elapsed:.1f}s', flush=True)
        return passed

    with ThreadPoolExecutor(len(cases)) as pool:
        if not all(list(pool.map(run,range(len(cases))))):
            raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('chip', type=Path)
    parser.add_argument('--short', action='store_true')
    args = parser.parse_args()
    replay(args.chip, args.short)
