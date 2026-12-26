"""Recompile host RX cases and count validated page migrations without caching builds."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from uniform import ROOT
from rx_pages import bind_pages
from migrate import encode, read


def audit(census, images, compiler):
    sys.path.insert(0,str(compiler/'experiments/arch_study'))
    from grid15_census import workloads
    source = dict(workloads())
    rows = list(json.loads(census.read_text()).items())
    cli = os.environ.get('SPATIAL_FRONTEND',compiler/'target/debug/spatial')

    def check(path):
        name, meta = rows[int(path.name.split('-')[0])]
        encode(read(path))
        if 'host' not in meta['ports']:
            return 'no host RX'
        with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
            src = Path(tmp)/Path(name).name
            src.write_bytes(source[name])
            subprocess.run([cli,'build',src],cwd=tmp,stdout=subprocess.DEVNULL,
                           check=True,timeout=120)
            vector, = (src.parent/'target').glob('*.hex')
            if read(vector) != read(path):
                raise ValueError(f'nonmatching image {name}')
            if bind_pages(vector.with_suffix('')):
                encode(read(vector))
                return 'page eligible'
            print('retained host',name,flush=True)
            return 'host required'

    with ThreadPoolExecutor(4) as jobs:
        print(Counter(jobs.map(check,sorted(images.glob('*.hex')))))


if __name__ == '__main__':
    audit(*map(Path,sys.argv[1:]))
