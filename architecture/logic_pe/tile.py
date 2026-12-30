"""One edge of a production paired logic tile, including its visible outputs."""
from typing import NamedTuple

from peak import Peak, family, family_closure, name_outputs

from architecture.primitives.transition import adapter
from architecture.logic_pe.datapath import evaluate, write_enable
from architecture.logic_pe.isa import (ADJACENT_BASE, ALT_ENABLE, LUT_BITS, LUT_COUNT,
                                       OUTPUT_BASE, WIDE_BIT, decode)


def local_pool(k, pins, q, host):
    """Rotate the data pins only. Write enables see the unrotated pins."""
    data = [pins[(i + k) % 6] for i in range(6)]
    flags = [host[(i + k) % 4] for i in range(4)]
    return data + list(q) + flags + list(pins[6:])


@family_closure
def paired_tile(family):
    Bit = family.Bit
    Config = family.BitVector[344]
    Byte = family.BitVector[8]
    Nibble = family.BitVector[4]

    class PairedTile(Peak):
        def __init__(self, q=None, h=None):
            # The lowering pass supplies the register outputs at the clock boundary.
            self.q = family.gen_attr_register(Byte, 0)() if q is None else q
            self.h = family.gen_attr_register(Nibble, 0)() if h is None else h

        def __call__(self, cfg: Config, pins: Byte, hmask: Nibble, hdata: Nibble,
                     rst_n: Bit, run: Bit, hw: Bit) -> Nibble:
            q, h = self.q, self.h
            instructions = [decode(cfg[k * LUT_BITS:(k + 1) * LUT_BITS])
                            for k in range(LUT_COUNT)]
            values = [evaluate(local_pool(k, pins, q, h), inst)
                      for k, inst in enumerate(instructions)]

            # Wide mode uses registered Q4 to choose between two cofactors.
            wide = cfg[WIDE_BIT]
            enable_pins = list(pins[:4]) + [
                cfg[ALT_ENABLE].ite(pins[i + 2], pins[i]) for i in (4, 5)]
            next_q = []
            for k, inst in enumerate(instructions):
                data = values[k]
                if k in (4, 5):
                    data = (wide & q[4]).ite(values[k + 2], data)
                enabled = write_enable(Bit, enable_pins, inst)
                normal = (rst_n & run).ite(enabled.ite(data, q[k]), inst.initial)
                # Wide output registers keep sampling even when stopped.
                if k < 4:
                    normal = wide.ite(rst_n & data, normal)
                next_q.append(normal)

            outputs = []
            for k in range(4):
                low = cfg[ADJACENT_BASE + k].ite(q[(k + 1) % 4], q[k])
                outputs.append(cfg[OUTPUT_BASE + k].ite(q[k + 4], low))
            written = (h & ~hmask) | (hdata & hmask)
            # Bit muxes keep the generated host register portable to Yosys.
            next_h = Nibble([(rst_n & run) & hw.ite(new, old)
                             for new, old in zip(written, h)])
            self.q, self.h = Byte(next_q), next_h
            return Nibble(outputs)
    return PairedTile


class Step(NamedTuple):
    next_q: object
    outputs: object
    next_h: object


@family_closure
def paired_step(family):
    byte, nibble = family.BitVector[8], family.BitVector[4]

    @adapter(paired_tile(family), {"q": byte, "h": nibble}, before="hmask")
    @name_outputs(next_q=byte, outputs=nibble, next_h=nibble)
    def PairedStep(tile, outputs):
        return Step(tile.q, outputs, tile.h)
    return PairedStep


def cycle(cfg, pins, *, q=0, h=0, rst_n=True, run=True, hw=False, hmask=0, hdata=0):
    """Run one cycle using ordinary integers, including the current Q and H state."""
    py = family.PyFamily()
    bits = py.BitVector
    result = paired_step(py)()(bits[344](cfg), bits[8](pins), bits[8](q), bits[4](h),
                               bits[4](hmask), bits[4](hdata), py.Bit(rst_n), py.Bit(run), py.Bit(hw))
    return Step(*map(int, result))
