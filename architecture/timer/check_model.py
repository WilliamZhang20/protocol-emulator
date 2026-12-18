"""Exhaustively check the event decoder against the timer and counter rules."""
from itertools import product
from events import events, family


def check():
    py = family.PyFamily()
    model = events(py)()
    count = 0
    for mode in range(8):
        for flags in product((0, 1), repeat=7):
            start, stop, aux, running, valid, last, due = flags
            actual = int(model(py.BitVector[3](mode), *map(py.Bit, flags)))
            fn = mode & 3
            enabled = running and not stop
            step = enabled and (not aux, aux, True, True)[fn]
            actions = (mode == 7 and stop != last,
                       (fn == 1 and not stop) or (fn == 2 and stop),
                       start and valid and not running and not stop,
                       enabled and fn == 3 and aux, step, step and due,
                       fn == 2, mode >= 4)
            assert actual == sum(int(flag) << i for i, flag in enumerate(actions)), (mode, flags)
            count += 1
    print(f'Timer decoder passed {count} cases')


def trace(w):
    from spec import cycle
    maximum = (1 << w) - 1
    q, _ = cycle(w, dict(valid=1, running=1, remaining=maximum), rst_n=False)
    assert not any(q.values())

    def edge(**kw):
        nonlocal q
        q, configured = cycle(w, q, **dict(dict(arm=1, live=1, resync=1, bounded=1), **kw))
        return configured

    edge(arm=0, cfg_we=1, cfg_first=2, cfg_period=10)
    assert edge(start=1) and q['remaining'] == 2
    edge(live_we=1, live_first=4, live_period=8)
    assert q['pending'] and q['remaining'] == 1
    edge(mode=0x203, phase=7, aux=1)
    assert q['tick'] and q['rise'] and q['remaining'] == 3
    assert not q['pending'] and q['period'] == 8 and q['first'] == 4
    edge(mode=3, phase=maximum, aux=1)
    assert q['remaining'] == maximum
    edge(mode=3, phase=maximum-5, aux=1)
    assert q['remaining'] == maximum
    edge(mode=2)
    edge(mode=2, aux=1)
    assert q['captured'] == 1 and q['elapsed'] == 1
    edge(arm=0, mode=7, cfg_we=1, cfg_first=2)
    for data, expected in ((1, 0), (0, 0), (0, 1), (0, 0)):
        edge(mode=7, start=1, stop=data)
        assert q["tick"] == expected
    assert q['level'] and not q['tick']
    print(f'Timer transition trace passed at W={w}')


if __name__ == '__main__':
    check()
    for width in (8, 16):
        trace(width)
