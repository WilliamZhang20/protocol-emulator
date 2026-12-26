"""Shared pin-level assertions."""
from cocotb.triggers import RisingEdge

class Failure(Exception):
    pass


def fmt(data):
    return '[' + ', '.join(f'0x{b:02X}' for b in data) + ']'


class Invariants:
    """`always` conditions, checked every cycle (same semantics as sim/harness.py)."""

    def __init__(self, dut, bus, invariants):
        self.dut, self.bus, self.invariants, self.problems = dut, bus, invariants, []

    def holds(self, node, now, before):
        if 'const' in node:
            return bool(node['const'])
        if 'edge' in node:
            (a, was_driven), (b, is_driven) = before[node['pin']], now[node['pin']]
            if not (was_driven and is_driven):
                return False
            return {'changed': a != b, 'rise': not a and b, 'fall': a and not b}[node['edge']]
        if 'pin' in node:
            return bool(now[node['pin']][0])
        x = self.holds(node['a'], now, before)
        if node['op'] == 'not':
            return not x
        y = self.holds(node['b'], now, before)
        return {'&&': x and y, '||': x or y, '==': x == y, '!=': x != y, 'implies': not x or y}[node['op']]

    async def run(self):
        before, cycle = None, 0
        while True:
            await RisingEdge(self.dut.clk)
            now = [(self.bus.level(p), self.bus.driven(p)) for p in range(getattr(self.bus, 'npads', 8))]
            for invariant in self.invariants:
                if before is not None and not self.holds(invariant['check'], now, before):
                    self.problems.append((invariant['name'], invariant['line'], cycle))
            before, cycle = now, cycle + 1
