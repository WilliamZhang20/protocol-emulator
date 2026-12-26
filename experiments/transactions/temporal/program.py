"""A label-based assembler for independently stored phase programs."""
from dataclasses import dataclass

OPS = ('WAIT','DELAY','COUNT','STREAK','CLOCK','TIMEOUT','SHIFT','XFER')
ROLES = {'T':OPS[:6], 'S':('WAIT','SHIFT','XFER'), 'F':OPS}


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


def assemble(role, depth, signals, program):
    if depth not in (1,2,4,8,16) or not 0 < len(program) <= depth:
        raise ValueError('invalid depth or program overflow')
    labels = {x.name:i for i,x in enumerate(program)}
    selectors = ['never','always',*signals]
    if len(labels)!=len(program) or '' in labels or len(set(selectors))!=len(selectors) or len(signals)>6:
        raise ValueError('duplicate label or invalid event map')
    words=[]
    for x in program:
        if x.op not in ROLES[role] or x.param not in range(4) or x.emit not in range(4):
            raise ValueError(f'unsupported instruction {x}')
        if x.op=='TIMEOUT' and x.pred in ('always','never'):
            raise ValueError('timeout needs a routed early exit')
        try:
            a,b,c=(selectors.index(v) for v in (x.start,x.step,x.pred))
            y,n=(labels[target or x.name] for target in (x.yes,x.no))
        except (ValueError,KeyError) as exc:
            raise ValueError(f'unknown signal or label in {x}') from exc
        words.append(OPS.index(x.op)<<21 | a<<18 | b<<15 | c<<12 |
                     y<<8 | n<<4 | x.param<<2 | x.emit)
    return words


def timer(first, period, mode, phase):
    """Lower the actual timer configuration, preserving the two edge intervals."""
    if mode in (4,5,6):
        return [Step('count','COUNT' if mode==4 else 'STREAK',step='edge',param=3)]
    if mode not in (0,1,3) or not first or not period:
        return []
    if first==period:
        return [Step('loop','CLOCK','start','edge',param=1)]
    return [Step('first','CLOCK','start','edge',yes='loop'),
            Step('loop','CLOCK','start','edge',param=1)]
