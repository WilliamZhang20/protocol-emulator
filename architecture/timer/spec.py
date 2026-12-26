"""Timer transition relation. PyFamily executes it, MagmaFamily builds hardware."""
from events import events


def ports(w):
    return dict(arm=1, cfg_we=1, cfg_first=w, cfg_period=w, mode=16, phase=w,
                live_we=1, live_first=w, live_period=w, start=1, stop=1, aux=1,
                live=1, resync=1, bounded=1)


def state(w):
    return dict(first=w, period=w, remaining=w, next_first=w, next_period=w,
                elapsed=w, valid=1, pending=1, last=1, running=1, tick=1,
                level=1, rise=1, fall=1, captured=w)


def correct_phase(family, width, remaining, period, phase, max_jump, bounded):
    """Choose the nearest phase, limit its movement, then saturate to [1, max]."""
    word = family.BitVector[width]
    wide = family.BitVector[width + 1]
    unsigned = family.Unsigned[width + 1]

    def extend(value):
        return value.concat(family.BitVector[1](0))

    # A phase more than half a period behind the counter refers to the
    # following period. Keep the carry through both clamp comparisons.
    phase = extend(phase)
    half_period = period[1:].concat(family.BitVector[2](0))
    late = unsigned(extend(remaining)) > unsigned(phase + half_period)
    target = late.ite(phase + extend(period), phase)

    jump = wide(list(max_jump) + [family.Bit(0)] * (width - 7))
    limited = bounded & (jump != wide(0))
    low = (unsigned(extend(remaining)) > unsigned(jump)).ite(extend(remaining) - jump, wide(0))
    high = extend(remaining) + jump
    below = unsigned(target) < unsigned(low)
    above = unsigned(target) > unsigned(high)
    clamped = below.ite(low, above.ite(high, target))
    corrected = limited.ite(clamped, target)
    saturated = corrected[width].ite(word((1 << width) - 1), corrected[:width])
    return (saturated == word(0)).ite(word(1), saturated)


def transition(family, w, q, i):
    """One rising edge outside reset. Return register inputs and current status."""
    bits = family.BitVector
    word = bits[w]
    zero, one = word(0), word(1)
    r, first, period = q['remaining'], q['first'], q['period']
    arm, start, stop, aux, mode = (i[k] for k in ('arm', 'start', 'stop', 'aux', 'mode'))
    actions = events(family)()(mode[:3], start, stop, aux, q['running'], q['valid'],
                               q['last'], r == one)
    restart_one, restart_zero, load, adjust, step, expire, capture, counter = actions
    timer = arm & ~counter
    write = ~arm & i['cfg_we']
    live = arm & i['live_we']
    queue = live & ~counter & i['live'] & (i['live_first'] != zero) & (i['live_period'] != zero)
    take = q['pending'] & ~i['live_we']
    commit = timer & take & (load | expire)
    active_first = take.ite(q['next_first'], first)
    reload = take.ite(q['next_period'], period)

    # One subtractor serves countdown, ordinary step and equal-run restart.
    operand = restart_one.ite(first, r)
    dec = operand - one
    counted = restart_zero.ite(first, (operand == zero).ite(zero, dec))
    limit = write.ite(i['cfg_first'], first)
    count_step = arm & ~i['live_we'] & ~aux & start
    after_count = start.ite(counted, r)
    after_reload = aux.ite(first, after_count)
    while_armed = i['live_we'].ite(i['live_first'], after_reload)
    counter_value = (~arm).ite(limit, while_armed)
    reached = count_step & (r != zero) & (counted == zero)

    resynced = correct_phase(family, w, r, period, i['phase'], mode[8:16], i['bounded'])
    advance = (adjust & i['resync']).ite(resynced, expire.ite(reload, dec))
    countdown = (~arm | stop).ite(zero, load.ite(active_first, step.ite(advance, r)))

    # Capture runs independently of the periodic timer. A due expiry and
    # a correction on the same edge both take effect.
    elapsed = q['elapsed']
    increment = (elapsed == word((1 << w)-1)).ite(elapsed, elapsed + one)
    elapsed_next = capture.ite(aux.ite(one, increment), elapsed)
    captured = (capture & aux).ite(elapsed, q['captured'])
    pulse = timer & expire
    configured = (q['valid'] | counter) & (mode[3:8] == bits[5](0))
    valid = counter | ((i['cfg_first'] != zero) & (i['cfg_period'] != zero))
    counter_level = (~arm | live | aux | start).ite(counter_value == zero, q['level'])
    d = dict(
        first=(counter & live).ite(i['live_first'], commit.ite(q['next_first'], limit)),
        period=write.ite(i['cfg_period'], commit.ite(q['next_period'], period)),
        remaining=counter.ite(counter_value, countdown),
        next_first=queue.ite(i['live_first'], q['next_first']),
        next_period=queue.ite(i['live_period'], q['next_period']),
        elapsed=timer.ite(elapsed_next, zero),
        valid=write.ite(valid, q['valid']),
        pending=timer & (queue | (q['pending'] & ~commit)),
        last=counter.ite(arm & count_step.ite(stop, q['last']), q['last']),
        running=timer & ~stop & (q['running'] | load),
        tick=counter.ite(reached, pulse),
        level=counter.ite(counter_level, arm & ~stop & (q['level'] ^ expire)),
        rise=pulse & ~q['level'], fall=pulse & q['level'],
        captured=timer.ite(captured, zero))
    return d, configured


def cycle(w, previous, *, rst_n=True, **inputs):
    """Execute a clock edge with integer ports. Omitted inputs default to zero."""
    from peak import family
    py = family.PyFamily()

    def typed(layout, data):
        unknown = data.keys() - layout.keys()
        if unknown:
            raise KeyError(unknown)
        return {k: (py.Bit if n == 1 else py.BitVector[n])(data.get(k, 0))
                for k, n in layout.items()}

    q = typed(state(w), previous)
    i = typed(ports(w), inputs)
    d, configured = transition(py, w, q, i)
    return {k: int(v) if rst_n else 0 for k, v in d.items()}, int(configured)
