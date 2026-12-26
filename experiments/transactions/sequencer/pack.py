"""Lower timer constants and bind full-duplex traffic to adjacent SRAM ports."""
from clusters import HUB, GROUPS
from local import put


def check_serial(v, base):
    # The six fabric sink muxes do the routing. Each local datapath
    # takes only the canonical GRID15 roles, including disabled inputs.
    step,io,burst = (v >> (base+off) & 65535 for off in (384,400,416))
    if step & ~0x1182 or step & 0x180 == 0x180:
        raise ValueError('noncanonical shift or sampling selector')
    if io & ~0x3841:
        raise ValueError('noncanonical start or data selector')
    if burst & ~0x61e2 or burst & 0x180 not in (0,0x180):
        raise ValueError('noncanonical burst or abort selector')


def compact(v):
    for c in HUB:
        base = 512*c
        if v >> (base+226) & 15:
            raise ValueError('cluster selection already programmed')
        if not v >> (base+224) & 1:
            check_serial(v,base)
            continue
        mode = v >> (base+400) & 65535
        if mode > 7:
            raise ValueError('bounded phase correction requires the full implementation')
        if mode == 3:
            first = v >> (base+160) & 65535
            period = v >> (base+176) & 65535
            phase = v >> (base+416) & 65535
            if max(first,period+phase) > 255:
                raise ValueError('phase correction needs more than eight bits')
            settings = 3 | max(1,phase)<<8 | (phase+period)<<16 | (phase+period//2)<<24
            v = put(v,base+400,32,settings)
    # Physical stream IDs are retained at the five adapters. Each direction
    # independently chooses a single local client. Avoid silent oversubscription.
    used = set()
    for i in (109,113,117,121):
        if i >= 117 and not v >> (7680+125) & 1:
            continue
        c = v >> (7680+i) & 15
        if c == 15:
            continue
        if c not in HUB:
            raise ValueError('invalid stream client')
        hub = HUB[c]
        shift = 226 if i in (113,121) else 228
        if (hub,shift) in used:
            raise ValueError('two clients on the same local stream direction')
        used.add((hub,shift))
        v = put(v,7680+i,4,hub)
        v = put(v,512*hub+shift,2,GROUPS[hub][1].index(c))
    if v >> ((64*5+19)*8) & 63:
        raise ValueError('page mask needs remapping')
    return v
