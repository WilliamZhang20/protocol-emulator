"""Pack two cascaded one-bit sampled counters and an optional delay in a LUT PE."""
from architecture.logic.isa import assemble, encode, truth_table
from .compiler import Actor


def sample_program():
    # The six ordinary inputs rotate by LUT index. q0 samples the line,
    # q1 holds the accepted value, q2 pulses on expiry of q4:q3.
    def lut(pins, fn, enable='always'):
        return encode(truth_table(fn), pins=pins.split(), enable=enable)

    return assemble([
        lut('in1 in2 in3 in0', lambda a,b,c,d: a, 'in0'),
        lut('in1 in4 q0 q1', lambda a,b,c,d: 0 if b else c if a else d),
        lut('in1 q3 in3 q4', lambda a,b,c,d: d and not (a or b)),
        lut('q4 q3 in3 in0', lambda a,b,c,d: a if b else d),
        lut('q4 q3 in5 in0', lambda a,b,c,d: 1-a if b else c),
    ])


def pack_samples(timers, serial, sources, uses, protected):
    """Return a replacement actor and tap aliases only for exact patterns."""
    singles = {c for c, words in timers.items()
               if words == [1,1,5,0] and c not in protected
               and not any(uses[str(c),k] for k in (1,2,3))}
    for hold in sorted(singles):
        accept, value, clear = sources[hold]
        if not isinstance(value, tuple) or value[1] != 0:
            continue
        sample = int(value[0])
        if sample == hold or sample not in singles or sources[sample][2]:
            continue
        edge, data, _ = sources[sample]
        request = 0
        aliases = {value: ('samples',0), (str(hold),0): ('samples',1)}
        for c, words in serial.items():
            if (words == [2,2,1,0,0,0,0] and sources[c][1:] == [1,0,0,0,0]
                    and c not in protected and not any(uses[str(c),k] for k in (0,2,3))):
                request = sources[c][0]
                aliases[str(c),1] = ('samples',2)
                break
        pins = (edge,data,accept,request,0,clear)
        events = tuple((str(i),aliases.get(pin,pin)) for i,pin in enumerate(pins))
        return Actor('samples','L',events=events,lut=sample_program()), aliases
    return None, {}
