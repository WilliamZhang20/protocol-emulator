"""Estimate isolated LUT_CASCADE tile areas before and after sink banking."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[3]


def synth(src, lib, kind, width):
    tile = (src / f'tile_{kind}.v').read_text()
    assert tile.count('.narrow(narrow)') == tile.count('.source(source)') == 1
    tile = tile.replace('.narrow(narrow)', f".narrow(1'b{int(width < 30)})")
    tile = tile.replace('.source(source)', f".source({{{60-width}'b0,source[{width-1}:0]}})")
    (src / 'tile.v').write_text((src / f'{kind}_pe.v').read_text() + tile)
    script = f"""
        read_liberty -lib -ignore_miss_func {lib}
        read_verilog -DSYNTHESIS -DLUT_CASCADE cell_config.v config_latch.v config_bank.v sink_mux.v fabric_tap.v tile.v
        synth -flatten -top tile_{kind} -noabc
        dfflibmap -liberty {lib}
        abc -liberty {lib}
        stat -liberty {lib}
    """
    log = subprocess.check_output([ROOT / '.tools/oss-cad-suite/bin/yosys', '-p', script],
                                  cwd=src, text=True)
    return float(re.findall(r'Chip area for module .*?: ([\d.]+)', log)[-1])


# Instances with 18, 24 and 36 wired sources (corners, boundaries, interior).
COUNTS = {'logic': (1, 2, 0), 'timer': (2, 4, 1),
          'shifter': (1, 2, 1), 'crc': (0, 0, 1)}


def areas(lib, revision):
    lib = str(Path(lib).resolve())
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp)
        for file in (ROOT / 'src').glob('*.v'):
            shutil.copy(file, src)
        mux = src / 'sink_mux.v'
        current = mux.read_text()
        original = subprocess.check_output(['git', 'show', revision + ':src/sink_mux.v'],
                                           cwd=ROOT, text=True)
        for kind, counts in COUNTS.items():
            for width, count in zip((18, 24, 36), counts):
                if not count:
                    continue
                pair = []
                for source in (original, current):
                    mux.write_text(source)
                    pair.append(synth(src, lib, kind, width))
                print(kind, width, count, *map(round, pair), flush=True)


if __name__ == '__main__':
    areas(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else '6deefde')
