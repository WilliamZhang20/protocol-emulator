"""GRID12 local programs. Four packed words occupy ten configuration bytes."""
from dataclasses import dataclass

OPS = ('WAIT', 'DELAY', 'COUNT', 'STREAK', 'CLOCK', 'TIMEOUT', 'SHIFT', 'XFER')
ROLES = {'T': OPS[:6], 'S': ('WAIT', 'SHIFT', 'XFER'), 'F': OPS}
WIDTH = 20
DEPTH = 4
# Fields run from LSB to MSB. These slices also index PEak bit vectors.
TAG, PARAM, FALSE_PC, TRUE_PC = (slice(i, i+2) for i in range(0, 8, 2))
PRED, STEP, START, OP = (slice(i, i+3) for i in range(8, WIDTH, 3))


@dataclass(frozen=True)
class Step:
    name: str
    op: str
    start: str = 'always'
    step: str = 'always'
    pred: str = 'always'
    yes: str = ''
    no: str = ''
    param: int = 0
    emit: int = 0
    din: str = ''  # optional event name in the per-PC data side table


def assemble(role, signals, program):
    if role not in ROLES or not 1 <= len(program) <= DEPTH:
        raise ValueError('invalid role or program depth')
    labels = {inst.name: i for i, inst in enumerate(program)}
    events = ['never', 'always', *signals]
    if len(labels) != len(program) or '' in labels:
        raise ValueError('duplicate or empty label')
    if len(events) > 8 or len(set(events)) != len(events):
        raise ValueError('invalid event bindings')
    code = 0
    for pc, inst in enumerate(program):
        if inst.op not in ROLES[role] or inst.param not in range(4) or inst.emit not in range(4):
            raise ValueError(f'unsupported instruction {inst}')
        if inst.op == 'TIMEOUT' and inst.pred in ('never', 'always'):
            raise ValueError('timeout requires a routed early exit')
        try:
            fields = [(OP, OPS.index(inst.op)), (START, events.index(inst.start)),
                      (STEP, events.index(inst.step)), (PRED, events.index(inst.pred)),
                      (TRUE_PC, labels[inst.yes or inst.name]),
                      (FALSE_PC, labels[inst.no or inst.name]),
                      (PARAM, inst.param), (TAG, inst.emit)]
        except (KeyError, ValueError) as exc:
            raise ValueError(f'unbound event or target in {inst}') from exc
        code |= sum(v << field.start for field, v in fields) << (WIDTH * pc)
    return code.to_bytes(WIDTH * DEPTH // 8, 'little')
