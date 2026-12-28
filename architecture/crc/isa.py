"""Shared instruction encoding for temporal integrity units."""

from dataclasses import dataclass


from architecture.pe.isa import DEPTH

OPS = ("crc7", "crc16", "crc32", "split16", "xor8", "sum8", "parity", "custom32")
TABLE_OPS = OPS[:-1] + ("crc8",)
WIDTH = 11
STORE = DEPTH * WIDTH


@dataclass(frozen=True)
class Phase:
    op: str
    success: int
    failure: int = None
    source: int = 0
    retain: bool = False
    verify: bool = False
    paired: bool = False
    alternate: bool = False


def assemble(*phases, table=False):
    """Success and failure are local PCs. Source selects a routed transaction bundle."""
    if not 1 <= len(phases) <= DEPTH:
        raise ValueError("invalid program length")
    code = 0
    for pc, phase in enumerate(phases):
        bad = phase.success if phase.failure is None else phase.failure
        if phase.source not in (0, 1) or any(
            i not in range(len(phases)) for i in (phase.success, bad)
        ):
            raise ValueError("invalid source or branch")
        if phase.alternate and (not table or phase.op in ("sum8", "xor8", "parity")):
            raise ValueError("alternate polynomial requires a table CRC instruction")
        if phase.retain and any(
            (phases[i].op, phases[i].alternate) != (phase.op, phase.alternate)
            for i in (phase.success, bad)
        ):
            raise ValueError("retention requires a compatible successor")
        word = (
            (TABLE_OPS if table else OPS).index(phase.op)
            | phase.source << 3
            | phase.success << 4
            | bad << 6
            | int(phase.retain) << 8
            | int(phase.verify) << 9
            | int(phase.paired) << 10
        )
        code |= word << (pc * WIDTH)
        code |= int(phase.alternate) << (STORE + pc)
    return code
