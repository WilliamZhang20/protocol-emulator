"""Symbolically compare the production kernels with their PEak semantics."""
import argparse
from peak import family
from architecture.blocks import BLOCKS, module
from architecture.verification.formal.prove import lowered
from architecture.verification.formal.prove_rx import prove_rx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys', default='yosys')
    args = parser.parse_args()
    prove_rx()
    for output, (_, models) in BLOCKS.items():
        # These targets run the same comparison alongside dedicated proofs.
        if output in {"grid12_loader", "temporal_grid", "temporal_pe"}:
            continue
        for model in models:
            lowered(family.SMTFamily(), model, module(model, output), args.yosys, f'src/{output}.v')


if __name__ == '__main__':
    main()
