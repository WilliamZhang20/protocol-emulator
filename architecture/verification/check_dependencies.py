"""Mutation and adversarial cases for routing and local progress contracts."""
import unittest

from architecture.compiler.mapping import Actor, compile_array
from architecture.compiler.islands import plan
from architecture.compiler.lower import lower_program
from architecture.compiler.program import Program
from architecture.compiler.buffers import allocate
from architecture.compiler.dependencies import check_streams, input_origin, origin, verify_ports, verify_routes
from architecture.interconnect.fabric import EDGE, SITES, TILES, SWITCH_BASE, Congestion, Tap, route, connections
from architecture.pe.isa import Step
from architecture.memory.allocate import schedule


def waiter(name,source):
    return Actor(name,'T',(Step('wait','WAIT','event'),),
                 events=(('event',source),),exports=('pulse0',))


class Checks(unittest.TestCase):
    def test_cb_matching_and_row_data(self):
        # The fourth choice on H1 admits track 8 alongside track 7.
        code, pins = connections(5, frozenset((7,8,16)))
        self.assertEqual((code, pins[7], pins[8], pins[16]), (12,6,7,13))
        self.assertIsNone(connections(5, frozenset((7,8,10))))
        self.assertIsNone(connections(5, frozenset((13,15))))
        with self.assertRaisesRegex(Congestion,'service'):
            compile_array([Actor('busy','L',events=(('a',32),('b',33),('c',34)))])
        receiver = Actor('pair','S',site=4,constants=(8,),data=20,
                         events=(('beat',21),('alternate',22)),
                         program=(Step('a','SHIFT',step='beat',yes='b'),
                                  Step('b','SHIFT',step='beat',yes='a',din='alternate')))
        image, _ = compile_array([receiver])
        beat = (int.from_bytes(image[256:259], 'little') >> 11 & 7) - 2
        alternate = (image[256+13] >> 2 & 3) - 1
        self.assertIn(alternate, range(3))
        self.assertIn(beat, range(6))
        self.assertEqual(input_origin(image,4,alternate),22)
        self.assertEqual(input_origin(image,4,beat),21)
        with self.assertRaisesRegex(ValueError,'row DIN'):
            Actor('bad','S',program=(Step('a','SHIFT',din='missing'),)).encode()

    def test_reassign_horizontal_taps(self):
        # E0 is fixed. Pin 2 accepts only H1, so E1 and E2 must swap taps.
        src = Actor('src','L',site=0)
        dst = Actor('dst','L',site=2,events=(('a',('src',0)),('b',0),
                                             ('c',('src',1)),('d',('src',2))))
        image,_ = compile_array([src,dst])
        self.assertEqual(image[128] & 15, 1)
        self.assertEqual(input_origin(image,2,2),Tap(0,1))
        self.assertEqual(input_origin(image,2,3),Tap(0,2))

    def test_edge_locality(self):
        self.assertEqual({p for p,r in enumerate(TILES) if r in 'SF'}, {3,4,7,8,11})
        for p in SITES:
            for port in range(4):
                image = bytearray(896)
                image[852+port] = p+1
                if p in ((4,8) if port < 2 else (3,7,11)):
                    check_streams(image,{})
                else:
                    with self.assertRaisesRegex(ValueError,'invalid DMA binding'):
                        check_streams(image,{})
        # Availability is local. The east PE cannot subscribe to the west bank.
        for site,local,remote in ((1,36,37),(6,37,36)):
            image,_ = compile_array([Actor('watch','T',site=site,events=(('go',local),),
                                          program=(Step('wait','WAIT','go'),))])
            self.assertEqual(input_origin(image,site,0),local)
            with self.assertRaises(Congestion):
                compile_array([Actor('watch','T',site=site,events=(('go',remote),),
                                     program=(Step('wait','WAIT','go'),))])

    def test_sparse_event_operands(self):
        # Service 0 is wired only to E0, so the GPIO must move to E1.
        actor = Actor('pins','T',site=1,
                      events=(('pad',55),('service',32),('off',0),('on',1)),
                      program=(Step('a','WAIT','pad','service','off',yes='b'),
                               Step('b','WAIT','on','pad','service')))
        image, _ = compile_array([actor])
        words = int.from_bytes(image[64:69], 'little')
        operands = [(words >> (20*pc+shift)) & 7
                    for pc in range(2) for shift in (14,11,8)]
        self.assertEqual(operands, [3,2,0,1,3,2])
        self.assertEqual(input_origin(image,1,0),32)
        self.assertEqual(input_origin(image,1,1),55)
        with self.assertRaises(Congestion):
            compile_array([Actor('corner','L',site=0,
                                 events=tuple((str(i),20+i) for i in range(5)))])

    def test_every_tap_to_every_site(self):
        for src in SITES:
            for dst in SITES:
                for k in range(4):
                    source = Tap(src,k)
                    code, sinks = route({(dst,0):source})
                    self.assertEqual(origin(bytes(SWITCH_BASE)+code,dst,sinks[dst,0]),source)

    def test_io_is_local_or_routed(self):
        for event in (*range(20,32), *range(52,56)):
            code, sinks = route({(p,0):event for p in SITES})
            for p in SITES:
                self.assertEqual(origin(bytes(SWITCH_BASE)+code,p,sinks[p,0]),event)
                if p not in (0,1,4):
                    self.assertIn(sinks[p,0],range(6,20))
                    with self.assertRaisesRegex(ValueError,'disconnected'):
                        origin(bytes(SWITCH_BASE)+code,p,event)

    def test_io_shares_links_with_pe_routes(self):
        # Occupy S1 east with two PE taps. The remaining lane carries one
        # multicast event. Another signal must approach from S4 via the north turn.
        nets = {(2,0):Tap(1,0), (2,1):Tap(1,1), (2,2):55, (3,0):55}
        code, sinks = route(nets)
        for (p,k), expected in nets.items():
            self.assertEqual(origin(bytes(SWITCH_BASE)+code,p,sinks[p,k]),expected)
        nets[3,1] = 20
        code, sinks = route(nets)
        self.assertIn(sinks[3,1],range(12,16))
        self.assertEqual(origin(bytes(SWITCH_BASE)+code,3,sinks[3,1]),20)
        # Occupy S4 east as well, leaving no injection path across columns.
        with self.assertRaises(Congestion):
            route({**nets, **{(5,i):Tap(4,i) for i in range(3)}})

    def test_every_boundary_signal_to_every_site(self):
        for signal in EDGE:
            for dst in SITES:
                code, sinks = route({(dst,0):signal})
                self.assertEqual(origin(bytes(SWITCH_BASE)+code,dst,sinks[dst,0]),signal)

    def test_bank_local_ownership(self):
        both = {"reader":dict(base=1024,bytes=1024), "writer2":dict(base=0,bytes=1024)}
        rows = allocate(both, set(both))
        self.assertEqual((rows["reader"]["base"],rows["writer2"]["base"]), (0,1024))
        with self.assertRaises(ValueError):
            allocate({"reader":dict(base=0,bytes=1025)}, {"reader"})
        with self.assertRaises(ValueError):
            allocate({}, {"writer2"})
        with self.assertRaisesRegex(ValueError,"mailbox"):
            plan({"west":dict(tx_advance=1)}, [0,None,None,None], [])
        with self.assertRaisesRegex(ValueError,"page mode"):
            plan({"east":dict(rx_data=0,rx_capture=1)}, [None]*4, [2])
        with self.assertRaisesRegex(ValueError,"disabled"):
            plan({"west":dict(tx_advance="east.rx_room")}, [None]*4, [])

    def test_return_paths_and_corruption(self):
        cfg = {"east":dict(tx_advance=["x",0],rx_capture=52,rx_data="east.tx_data")}
        edge = plan(cfg, [None]*4, [])
        data, _ = compile_array([Actor("x","L",site=5)],islands=edge)
        ports = {(7,9):Tap(5,0), (7,10):52, (7,11):"east.tx_data"}
        verify_ports(data,ports)
        corrupt = bytearray(data)
        corrupt[11*64+54] &= 0xf0
        with self.assertRaisesRegex(ValueError,"wrong return"):
            verify_ports(corrupt,ports)

    def test_paired_crc_program_and_polynomials(self):
        phases = [dict(op="crc7",success=1,alternate=True,source=1,paired=True),
                  dict(op="crc16",success=0,failure=1,verify=True,source=1)]
        crc = dict(phases=phases,data=55,enable=55,end=55,ack=1,shift=1)
        spec = {side:dict(crc=crc) for side in ("west","east")}
        image, meta = lower_program(Program({},islands=spec),dict(fabric={}))
        self.assertEqual(meta["fabric"]["crc_switches"],[8,11])
        for site in (8,11):
            addr = 64*site+38
            code = int.from_bytes(image[addr:addr+6],"little")
            self.assertEqual(code,0x458 | (0x249 << 11) | (1 << 44))
            self.assertEqual(image[addr+9] >> 4,1)
        with self.assertRaisesRegex(ValueError,"paired"):
            plan({"west":spec["west"]},[None]*4,[])
        for phase in (dict(op="custom32",success=0,source=1),
                      dict(op="crc8",success=1,source=1),
                      dict(op="crc8",success=0,source=0)):
            with self.assertRaises(ValueError):
                plan({"east":dict(crc=dict(phases=[phase]))},[None]*4,[])

    def test_multicast_and_corrupt_switch(self):
        image, placement = compile_array([waiter('a',20),waiter('b',('a',0)),waiter('c',('a',0))])
        nets = {}
        for site in (placement['b'], placement['c']):
            launch = (int.from_bytes(image[64*site:64*site+3], 'little') >> 14 & 7) - 2
            nets[site,launch] = Tap(placement['a'],0)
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
        image[855] = 0x44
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
