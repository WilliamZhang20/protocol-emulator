"""Schedule mutually exclusive actors before physical placement.

The current lifetime proof covers a counted DMA transfer followed by
host-triggered one-shots. The unfused graph remains a legal fallback.
"""
from dataclasses import dataclass, replace

from architecture.compiler.mapping import Actor, compile_array
from architecture.interconnect.fabric import Congestion
from architecture.pe.isa import Step


def delay_pairs(timers, sources, uses, functions, writes, event_number):
    """Fold a pair of one-shots only when the host waits out both intervals.

    A second launch during the second phase would need two independent
    counters. Check every firing site, including calls other than the one
    that consumes the final flag.
    """
    candidates = {
        c for c, (first, period, mode, phase) in timers.items()
        if first == period and first and not mode and not phase and c not in writes
        and sources[c][1:] == [(str(c),0),0]
        and not any(uses[str(c),k] for k in (1,2,3))
    }
    claimed = set()
    for second in sorted(candidates):
        trigger = sources[second][0]
        if not isinstance(trigger, tuple) or trigger[1]:
            continue
        if not trigger[0].isdigit():
            continue
        first = int(trigger[0])
        if first not in candidates or first == second or {first,second} & claimed:
            continue
        event = event_number(sources[first][0])
        if event is None:
            continue
        witnessed = False
        safe = True
        for fn in functions.values():
            steps = fn['steps']
            for i, step in enumerate(steps):
                if step.get('op') == 'wait' and step.get('flag', -1)//4 in (first,second):
                    safe &= step['flag']%4 == 0
                if step.get('op') == 'fire' and step['index'] == event:
                    witnessed = True
                    # Require consecutive waits. No intervening clear, return
                    # or second fire may erase or overlap a phase transition.
                    waits = steps[i+1:i+3]
                    safe &= [s.get('flag') for s in waits if s['op']=='wait'] == [4*first,4*second]
        if safe and witnessed:
            claimed.update((first,second))
            yield first,second


@dataclass(frozen=True)
class Schedule:
    actors: tuple
    routes: dict
    flags: dict

    def route(self, ref):
        return self.routes.get(ref, ref)

    def flag(self, ref):
        return self.flags.get(ref, ref)


def _bounded_transfer(steps, counter, launch, finish, waits):
    """Prove the counter marks the last word and every call drains the tail."""
    if [s['op'] for s in steps] != [
        'clear', 'send', 'param', 'fire', 'wait_bytes', 'fire', 'wait', 'wait', 'reply'
    ]:
        return False
    if 'arg' not in steps[1]:
        return False
    size = {'len': steps[1]['arg']}
    limit = steps[2]
    return (limit.get('reg') == 'limit' and str(limit['cell']) == counter
            and limit['value'] == {'op': '-', 'a': size, 'b': 1}
            and steps[3]['index'] == launch and steps[4]['count'] == size
            and steps[5]['index'] == finish
            and tuple(s['flag'] for s in steps[6:8]) == waits)


def _redirect(actor, routes):
    def move(ref):
        return routes.get(ref, ref)

    return replace(actor, events=tuple((key, move(ref)) for key, ref in actor.events),
                   clear=move(actor.clear), data=move(actor.data), sample=move(actor.sample))


def _delays(start, return_to, offset):
    """Allocate consecutive parameter slots and completion tags."""
    return (
        Step('hold', 'DELAY', start, yes='gap', param=offset, emit=offset),
        Step('gap', 'DELAY', yes=return_to, param=offset+1, emit=offset+1),
    )


def delay_actor(name, trigger, first, second):
    return Actor(name, 'T', _delays('start', 'hold', 0), (first, second),
                 (('start', trigger),), exports=('pulse0', 'pulse1'))


def transfer_program():
    """The count saturates after n-1 words, before the final transfer edge."""
    frame = Step('frame', 'XFER', 'start', 'advance', pred='last', yes='hold', no='frame')
    return (frame, *_delays('finish', 'frame', 1))


def _combine(actors, stream, counter, tail):
    """Allocate rows, event operands, tags and taps for a shared serial datapath."""
    program = transfer_program()
    events = stream.events + (('last', (counter.name, 0)), ('finish', tail.events[0][1]))
    merged = replace(stream, role='S', program=program, events=events,
                     constants=stream.constants + tail.constants,
                     exports=('pulse0', 'pulse1', 'serial', 'active'),
                     entry_busy=True, observe_tags=True)
    # The two old word taps were identical. Reclaim one for the first
    # delay. The last tag has only a host consumer, so needs no fabric tap.
    word = (stream.name, 0)
    hold = (stream.name, 1)
    routes = {(stream.name, 1): word, (tail.name, 0): hold}
    flags = {(tail.name, 0): hold, (tail.name, 1): (stream.name, 2)}
    result = tuple(merged if a == stream else _redirect(a, routes)
                   for a in actors if a != tail)
    return Schedule(result, routes, flags)


def _eligible(stream):
    # A static descriptor with no codec, abort, live parameter or bound
    # physical site. The two identical output taps are essential for packing.
    return (stream is not None and stream.role == 'S' and stream.site is None
            and not stream.clear and stream.program == (Step('frame', 'XFER', 'start', 'advance'),)
            and stream.exports == ('pulse0', 'pulse0', 'serial', 'active')
            and len(stream.constants) == 1 and not stream.constants[0] & 32
            and tuple(key for key, _ in stream.events) == ('start', 'advance'))


def schedules(actors, endpoints, interface, pairs, event_number, uses):
    """Yield smaller legal graphs first. Never infer lifetimes from a bare vector."""
    by_name = {a.name: a for a in actors}
    stream = by_name.get(str(endpoints[0]))
    functions = interface.get('functions', {})
    # Independent host stream access would bypass the call lifetime proof.
    exposed = any(s.get('port') in ('reader', 'writer') for s in interface.get('streams', {}).values())
    if functions and not exposed and endpoints[0] == endpoints[1] and _eligible(stream):
        for first, second in pairs.items():
            tail = by_name[str(first)]
            # P2's upper byte controls the line codec even in row zero.
            if tail.constants[1] > 255 or uses[str(second), 0] != 1:
                continue
            finish = event_number(tail.events[0][1])
            for counter in actors:
                if (counter.role != 'T' or len(counter.program) != 1
                        or counter.program[0].op != 'COUNT' or counter.program[0].param != 3
                        or counter.events != (('edge', (stream.name, 0)),)):
                    continue
                launch = event_number(counter.clear)
                if launch is None or finish is None or launch == finish:
                    continue
                if all(_bounded_transfer(f['steps'], counter.name, launch, finish,
                                         (4*first, 4*second)) for f in functions.values()):
                    yield _combine(actors, stream, counter, tail)
    yield Schedule(tuple(actors), {}, {})


def place(candidates, islands=None):
    """Back off only on physical pressure. Encoding errors are compiler bugs."""
    for schedule in candidates:
        try:
            if islands:
                bound = replace(islands, controls={k:schedule.route(v) for k,v in islands.controls.items()})
                image, placement = compile_array(schedule.actors, islands=bound)
            else:
                image, placement = compile_array(schedule.actors)
        except Congestion:
            if not schedule.routes:
                raise
        else:
            return image, placement, schedule
    raise Congestion('no legal temporal schedule')
