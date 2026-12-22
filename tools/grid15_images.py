"""Build pin-test images for GRID15 from current rev D switch programs."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=ROOT.parent/'protocol-emulator-compiler')
    parser.add_argument('--output', type=Path, default=ROOT/'build/grid15/current')
    parser.add_argument('--host-rx', action='store_true', help='preserve polling for secondary RX')
    args = parser.parse_args()
    sys.path[:0] = [str(args.compiler), str(args.compiler/'backend')]
    from fabric_graph.grid15 import compile_dir, NAME
    from mapping.cascade import convert

    for mode in ('compiled_sw', 'compiled_nibble_sw'):
        src = ROOT/'experiments/grid_fabric/reorg'/mode
        dest = args.output/mode
        compile_dir(src, dest, dma_rx=not args.host_rx)
        expected = {p.name.split('.')[0] for p in src.glob('*.mesh_3x5_edgeio_d_sw.hex')}
        for folder in (dest, args.output/'cascade'/mode):
            stale = {p.name.split('.')[0] for p in folder.glob(f'*.{NAME}.plan.json')} - expected
            if stale:
                raise ValueError(f'stale plans in {folder}: {sorted(stale)}. Choose a fresh --output.')
        for image in sorted(dest.glob(f'*.{NAME}.hex')):
            if image.name.split('.')[0] in expected:
                convert(image, args.output/'cascade'/mode)


if __name__ == '__main__':
    main()
