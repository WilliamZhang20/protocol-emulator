"""Site roles and physical event banks."""
from architecture.mesh.fabric import TILES
from architecture.mesh.pins import SERVICES


def array():
    fields = dict(ROLES=TILES)
    for name, (a, b) in SERVICES.items():
        # Short banks repeat their four inputs. Their high select bit is masked.
        wires = a + b * (8 // len(b))
        fields[name] = "{" + ",".join(f"events[{x-20}]" for x in reversed(wires)) + "}"
    return fields
