# Four-lane CRC experiment

[lanes.py](lanes.py) models four parallel remainders, nibble packing and
shared state. Run `python -m experiments.crc_lanes.check` in the PEak
environment to compare against the SMT model and simulate the overlay.
The production CRCs are documented in [the integrity guide](../../architecture/crc/temporal.md).
