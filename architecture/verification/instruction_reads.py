"""Concurrent instruction fetches across the temporal sites."""
from peak import family
from architecture.temporal_pe.decode import phase_control
from architecture.mesh.fabric import TILES
from architecture.temporal_pe.isa import WIDTH


def read_demand():
    """One legal simultaneous transition to a different row in every store."""
    f = family.PyFamily()
    decoder = phase_control(f)()
    requests = set()
    for site, kind in enumerate(TILES):
        if kind == 'L':
            continue
        word = (2 << 14) | (1 << 11) | (3 << 8) | (1 << 6) | (2 << 4)
        decoded = int(decoder(f.BitVector[WIDTH](word), f.BitVector[6](1 | ((site & 1) << 1))))
        assert decoded & 1
        target = (decoded >> 3) & 3
        assert target == (1 if site & 1 else 2)
        requests.add((site, target))
    return len(requests)
