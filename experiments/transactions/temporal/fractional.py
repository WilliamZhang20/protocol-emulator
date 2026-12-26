"""Replay private I3C payloads with one extra fabric edge per twelve half-bits."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def replay(chip, compiled=None, logs=None):
    chip=chip.resolve()
    if chip != ROOT and ROOT/'build' not in chip.parents:
        raise ValueError('expected the repository or an isolated overlay')
    peer=chip/'test/peers/i3c_controller.py'
    if 'I3C_OFFSET' not in peer.read_text():
        raise ValueError('the test peer lacks fractional clock support')
    if logs is None:
        logs=chip/('fractional_base' if compiled else 'fractional')
    logs=logs.resolve()
    logs.mkdir(parents=True,exist_ok=True)
    cores=sorted(os.sched_getaffinity(0))
    def run(offset):
        xml=logs/f'{offset}.xml'
        xml.unlink(missing_ok=True)
        env=dict(os.environ,CHIP_PROGRAM='i3c_sdr_12mhz',CHIP_COMPILED=str(compiled.resolve() if compiled else chip/'target'),
                 I3C_OFFSET=str(offset))
        with (logs/f'{offset}.log').open('w') as log:
            r=subprocess.run(['make','-s','-C',chip/'test','SIM=verilator',
                              f'COCOTB_RESULTS_FILE={xml}',f'SIM_CMD_PREFIX=taskset -c {cores[offset%len(cores)]}'],
                             stdout=log,stderr=subprocess.STDOUT,env=env)
        passed=not r.returncode and xml.exists() and not ElementTree.parse(xml).findall('.//failure')
        print(offset,'PASS' if passed else 'FAIL',flush=True)
        return passed
    with ThreadPoolExecutor(6) as pool:
        if not all(list(pool.map(run,range(12)))):
            raise SystemExit(1)


if __name__=='__main__':
    replay(Path(sys.argv[1]), *(Path(p) for p in sys.argv[2:]))
