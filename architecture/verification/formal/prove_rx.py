"""Induction for sharing one accepted byte between three RX consumers."""
from peak import family
from pysmt.shortcuts import Solver
import z3 as z

from architecture.io.packet_policy import header, ingress, verdict


def prove_rx():
    f = family.SMTFamily()
    # The original independent buffers may disagree only while invalid.
    def inputs(model, prefix):
        return {k: t(name=prefix + k) for k, t in model(f).input_t.field_dict.items()}

    rx = inputs(ingress, 'rx_')
    h = inputs(header, 'header_')
    p = inputs(verdict, 'policy_')
    sample = rx['sample']
    dma, learn, packet = [f.BitVector[8](name=name) for name in ('dma', 'learn', 'packet')]
    offer = f.Bit(name='offer')
    transfer = offer & rx['gated'].ite(~rx['pending'], rx['space'])
    rx['transfer'] = transfer
    p.update(run=rx['run'], ready=f.Bit(1), bad=f.Bit(0),
             valid=h['valid'] & (transfer | p['last']), data=sample)
    current = verdict(f)()(*p.values())
    p['data'] = packet
    previous = verdict(f)()(*p.values())
    boundary = p['last'] & ~current[1]
    h.update(run=rx['run'], transfer=transfer, data=rx['data'],
             boundary=boundary, wait_end=current[1])
    next_rx = ingress(f)()(*rx.values())
    next_header = header(f)()(*h.values())
    take = transfer & rx['run']
    dma_next = (take & rx['gated'] & rx['gate_open']).ite(rx['data'], dma)
    packet_next = (take & ~boundary).ite(rx['data'], packet)
    reference_next = (rx['run'] & rx['capture']).ite(learn, rx['reference'])

    def invariant(byte, pending, held, capture, learned, valid, buffered, count):
        return ((~pending | (byte == held)) & (~capture | (byte == learned)) &
                (~valid | (byte == buffered)) & (valid | (count == 0)))

    before = invariant(sample, rx['pending'], dma, rx['capture'], learn,
                       h['valid'], packet, p['count'])
    after = invariant(next_rx[5:13], next_rx[3], dma_next, next_rx[2], rx['data'],
                      next_header[6], packet_next, current[10:14])
    preserved = after & (current == previous) & (next_rx[13:] == reference_next)
    with Solver(name='z3') as bridge:
        for label, failure in [('reset', ~rx['run'] & ~after), ('step', before & ~preserved)]:
            solver = z.Solver()
            solver.add(bridge.converter.convert(failure.value))
            if solver.check() != z.unsat:
                raise AssertionError(('RX sample ' + label, solver.model()))
    print('PASS shared RX sample under stalls, learning, packet boundaries and reset')
