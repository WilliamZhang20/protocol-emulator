"""Symbolically compare the production kernels with their PEak semantics."""
import argparse
from peak import family
from architecture.grid12.blocks import BLOCKS, module
from architecture.grid12.verification.prove import lowered


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys', default='yosys')
    args = parser.parse_args()
    for output, (_, models) in BLOCKS.items():
        for model in models:
            lowered(family.SMTFamily(), model, module(model, output), args.yosys, f'src/{output}.v')


if __name__ == '__main__':
    main()
