"""Replay private I3C payloads with one extra fabric edge per twelve half-bits."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def replay(chip):
    chip=chip.resolve()
    if ROOT/'build' not in chip.parents:
        raise ValueError('expected isolated overlay')
    peer=chip/'test/peers/i3c_controller.py'
    if peer.is_symlink() or not peer.resolve().is_relative_to(chip):
        raise ValueError('expected copied peer')
    original=(ROOT/'test/peers/i3c_controller.py').read_text()
    modified=original.replace('    def tasks(self):','''    def _extra(self):
        if self.half != 2 or self._phase < 0:
            return 0
        self._phase = (self._phase+1)%12
        return int(self._phase == 0)

    def tasks(self):''').replace('        self.payload_half = payload_half',
        '        self._phase = -1\n        self.payload_half = payload_half').replace(
        '                        self.half = data_half',
        '                        self._phase = int(__import__("os").environ.get("I3C_OFFSET","-1"))\n                        self.half = data_half')
    for term in ('self.half - self.hold','self.half - self.half // 2'):
        modified=modified.replace('self.dut.clk, '+term+')','self.dut.clk, '+term+' + self._extra())')
    if modified.count('self._extra()')!=7:
        raise ValueError('peer changed')
    if peer.read_text() not in (original,modified):
        raise ValueError('unexpected local peer edits')
    compile(modified,str(peer),'exec')
    peer.write_text(modified)
    logs=chip/('fractional_base' if len(sys.argv)>2 else 'fractional')
    logs.mkdir(exist_ok=True)
    cores=sorted(os.sched_getaffinity(0))
    def run(offset):
        xml=logs/f'{offset}.xml'
        xml.unlink(missing_ok=True)
        env=dict(os.environ,CHIP_PROGRAM='i3c_sdr_12mhz',CHIP_COMPILED=str(Path(sys.argv[2]).resolve() if len(sys.argv)>2 else chip/'target'),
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
    replay(Path(sys.argv[1]))
