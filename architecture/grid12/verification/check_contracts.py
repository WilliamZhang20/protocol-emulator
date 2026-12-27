"""Positive and negative controls for end-to-end array deadlines."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import tempfile

from architecture.grid12.verification.contracts import check
from architecture.grid12.verification.formal_array import FrozenArray
from architecture.grid12.compiler.lower import lower, NATIVE


def run(yosys):
    here = Path(__file__).resolve().parents[1]
    path = here/'regressions'/f'spi_12mhz.{NATIVE}.hex'
    value = sum(int(word,16)<<(32*i) for i,word in enumerate(path.read_text().split()))
    image, meta = lower(value,json.loads(path.with_suffix('.mesh.json').read_text()))
    steps = meta['functions']['transfer']['steps']
    assert [s['flag'] for s in steps if s['op']=='wait']==[4,5]
    assert steps[2]['cell']==7 and image[852:854]==bytes([5,5])
    spec = json.loads((here/'examples/spi_response.json').read_text())
    with tempfile.TemporaryDirectory() as tmp:
        array = FrozenArray(yosys,tmp)
        check(array,image,spec)
        print('PASS SPI one-byte completion by edge 56, symbolic TX, RX and unrelated events')
        bad = deepcopy(spec)
        bad['inputs'].append(['events',4,4,1,0])
        try:
            check(array,image,bad)
        except ValueError as e:
            if 'inconsistent environment' not in str(e):
                raise
        else:
            raise AssertionError('vacuous proof accepted')
        bad = deepcopy(spec)
        bad['inputs'].remove(['events',44,44,17,16])
        bad['inputs'].append(['events',44,44,17,0])
        try:
            check(array,image,bad)
        except AssertionError as e:
            witness = e.args[0]
            assert spec['expect'][-1] in witness['failed']
        else:
            raise AssertionError('missed missing-finish deadlock')
        print('PASS rejected contradictory inputs and missing host finish')


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys',default='yosys')
    run(parser.parse_args().yosys)
