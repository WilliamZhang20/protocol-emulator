"""Screen CRC variants on copies of the full 36-source tile. No production edits."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from connection_area import ROOT, synth


def profiles(decoded):
    # The registered-width baseline is frozen at the last pre-compression build.
    original = subprocess.check_output(
        ['git', 'show', '6deefde:src/crc_pe.v'], cwd=ROOT, text=True)
    yield 'full', original
    yield 'decode', decoded
    polynomial = decoded.replace('shape[8]', "1'b0").replace('cfg_data[8] : additive', "1'b0 : additive")
    yield 'polynomial', polynomial
    pair = polynomial.replace("32'hffffffff >> (5'd31 - shape[4:0])", "shape[4] ? 32'hffffffff : 32'hffff")
    pair = pair.replace("32'd1 << shape[4:0]", "shape[4] ? 32'h80000000 : 32'h8000")
    pair = pair.replace("32'd1 << width_next", "width_next[4] ? 32'h80000000 : 32'h8000")
    yield '16/32', pair
    yield 'usb/ethernet', pair.replace('.poly(poly)', ".poly(shape[4] ? 32'h04c11db7 : 32'h8005)")
    yield 'disabled', decoded[:decoded.index('  reg [31:0] poly;')] + """
  assign out = 0;
  assign tail_out = 0;
  assign ok = 0;
  assign value = 0;
endmodule
"""


def inventory(directory):
    images = sorted(directory.glob('*.load.json'))
    print(len(images), 'load images')
    for image in images:
        fields = {v['reg']: v['value'] for v in json.loads(image.read_text())['pe_held']
                  if v['kind'] == 'crc'}
        if fields:
            print(image.name.split('.')[0], hex(fields[6]), hex(fields[0] | fields.get(1, 0) << 16))


if __name__ == '__main__':
    reorg = ROOT / 'experiments/grid_fabric/reorg'
    for directory in (reorg / 'compiled_sw', reorg / 'cascade/compiled_sw'):
        inventory(directory)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for f in (ROOT / 'src').glob('*.v'):
            shutil.copy(f, work)
        rtl = work / 'crc_pe.v'
        for name, text in profiles(rtl.read_text()):
            rtl.write_text(text)
            print(name, round(synth(work, str(Path(sys.argv[1]).resolve()), 'crc', 36)), flush=True)
