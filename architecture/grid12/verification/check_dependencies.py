"""Mutation and adversarial cases for routing and local progress contracts."""
import unittest

from architecture.grid12.compiler.mapping import Actor, compile_array
from architecture.grid12.compiler.dependencies import check_streams, origin, verify_routes
from architecture.grid12.interconnect.fabric import SITES, SWITCH_BASE, Tap, route
from architecture.grid12.pe.isa import Step
from architecture.grid12.memory.allocate import schedule


def waiter(name,source):
    return Actor(name,'T',(Step('wait','WAIT','event'),),
                 events=(('event',source),),exports=('pulse0',))


class Checks(unittest.TestCase):
    def test_every_tap_to_every_site(self):
        for src in SITES:
            for dst in SITES:
                for k in range(4):
                    source = Tap(src,k)
                    code, sinks = route({(dst,0):source})
                    self.assertEqual(origin(bytes(SWITCH_BASE)+code,dst,sinks[dst,0]),source)

    def test_multicast_and_corrupt_switch(self):
        image, placement = compile_array([waiter('a',20),waiter('b',('a',0)),waiter('c',('a',0))])
        nets = {(placement[n],0):Tap(placement['a'],0) for n in ('b','c')}
        verify_routes(image,nets)
        with self.assertRaisesRegex(ValueError,'disconnected'):
            verify_routes(image[:SWITCH_BASE]+bytes(84),nets)

    def test_circular_launch(self):
        for inputs in [[waiter('a',('a',0))],
                       [waiter('a',('b',0)),waiter('b',('a',0))]]:
            with self.assertRaisesRegex(ValueError,'unseeded launch cycle'):
                compile_array(inputs)

    def test_unreachable(self):
        actor = Actor('x','T',(Step('entry','WAIT'),Step('lost','WAIT')))
        with self.assertRaisesRegex(ValueError,'unreachable PCs'):
            compile_array([actor])

    def test_conditional_livelock(self):
        loop = Actor('x','F',(Step('x','WAIT',pred='exit',yes='end',no='y'),
                             Step('y','WAIT',yes='x'), Step('end','WAIT')),events=(('exit',20),))
        compile_array([loop])  # Allowed to poll indefinitely without a goal.
        with self.assertRaisesRegex(ValueError,'livelock'):
            compile_array([loop],goals={'x':'end'})
        finite = Actor('y','S',(Step('x','WAIT','go',yes='end'),Step('end','WAIT')),
                       events=(('go',20),))
        compile_array([finite],goals={'y':'end'})

    def test_dma_reservations(self):
        image = bytearray(896)
        with self.assertRaisesRegex(ValueError,'overlap'):
            check_streams(image,dict(reader=dict(base=0,bytes=12),writer=dict(base=10,bytes=5)))
        with self.assertRaisesRegex(ValueError,'contending'):
            check_streams(image,dict(reader=dict(base=0,bytes=12),reader2=dict(base=12,bytes=5)))
        image[855] = 0x33
        with self.assertRaisesRegex(ValueError,'duplicate'):
            check_streams(image,{})

    def test_stream_conflicts(self):
        with self.assertRaisesRegex(ValueError,'duplicate'):
            schedule([('reader',2),('reader2',2)],True)
        links = [('reader',2),('writer',2)]
        self.assertEqual(schedule(links,True)[0],1)
        self.assertEqual(schedule(links,False)[0],2)


if __name__=='__main__':
    unittest.main()
