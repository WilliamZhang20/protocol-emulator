"""Instrument an isolated RTL copy. Each fixture writes a separate event log."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from xml.etree import ElementTree

here = Path(__file__).resolve().parent
root = here.parents[2]
out = root/'build/rows/replay'
src = out/'src'
sim = out/'sim'


def run(job):
    path, offset = job
    name = path.name.split('.')[0]
    dest = out/path.parent.name
    dest.mkdir(exist_ok=True)
    tag = name if offset is None else f'{name}-{offset}'
    report = dest/(tag+'.xml')
    report.unlink(missing_ok=True)
    with (dest/(tag+'.log')).open('w') as log:
        subprocess.run(make+[f'COCOTB_RESULTS_FILE={report}',
                             f'COCOTB_PLUSARGS=+traffic={dest}/{tag}.flow',
                             f'SIM_CMD_PREFIX=taskset -c {cpus[hash(job)%len(cpus)]}'],
                       env=dict(os.environ,CHIP_PROGRAM=name,CHIP_COMPILED=str(path.parent),
                                I3C_OFFSET=str(offset if offset is not None else -1)),
                       stdout=log,stderr=subprocess.STDOUT,check=True)
    xml = ElementTree.parse(report)
    test, = xml.findall(".//testcase[@name='chip_compiled_programs']")
    assert test.find('skipped') is None and not xml.findall('.//failure'), path
    planned = json.loads(path.read_text())['tests']
    log = (dest/(tag+'.log')).read_text()
    if not planned or not all(f'test "{case["name"]}" passed' in log for case in planned):
        raise ValueError(f'missing pin check for {path}')
    print('PASS',dest.name,tag,flush=True)


if __name__ == '__main__':
    cpus = sorted(os.sched_getaffinity(0))
    shutil.copytree(root/'src', src, ignore=shutil.ignore_patterns('runs'), dirs_exist_ok=True)
    soc = src/'temporal_soc.v'
    soc.write_text(soc.read_text().replace('endmodule',(here/'trace.svh').read_text()+'\nendmodule',1))
    os.environ.update(GRID12='1',CHIP_CONTRACT='mesh_3x4_temporal',CCACHE_DISABLE='1',
                      COCOTB_TEST_FILTER='chip_compiled_programs')
    make = ['make','-s','-C',str(root/'test'),'SIM=verilator',f'SIM_BUILD={sim}',f'SRC_DIR={src}']
    subprocess.run(make+['-j6',str(sim/'Vtop')],check=True)
    jobs = [p for directory in sys.argv[1:] for p in Path(directory).resolve().glob('*.mesh_3x4_temporal.plan.json')]
    assert jobs
    jobs.sort(key=lambda p:'ethernet_tx_coded' not in p.name)
    tasks = [(p,i) for p in jobs for i in (range(12) if p.name.startswith('i3c_sdr_12mhz.') else [None])]
    with ThreadPoolExecutor(min(12,len(cpus))) as pool:
        list(pool.map(run,tasks))
