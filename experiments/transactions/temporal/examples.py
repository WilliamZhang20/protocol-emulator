"""Executable local programs. An event number is local to its receiving PE."""
from program import Step as I

# Each entry is (role, event bindings, constants, program).
EXAMPLES = {
    'uart_wire': ('S',['go'],[0x402a,0,62],[I('frame','XFER','go')]),
    'lead': ('S',['go','edge'],[0x0048],[I('id','XFER','go','edge')]),
    'uart_rx': ('T',['start'],[31,64],[
        I('center','CLOCK','start',yes='bits'),
        I('bits','CLOCK',param=1,emit=1)]),
    'spi': ('F',['go','fall','more'],[8,8,4],[
        I('word','XFER','go','fall','more','word','tail'),
        I('tail','DELAY',param=1,yes='gap',emit=1),
        I('gap','DELAY',param=2,yes='word',emit=2)]),
    'usb_turn': ('T',['eop','reply','tx_done'],[198,33,3],[
        I('turn','DELAY','eop',pred='reply',yes='tx',no='idle'),
        I('tx','WAIT','tx_done',yes='idle',emit=1),
        I('idle','DELAY',param=1,yes='turn',emit=2)]),
    'usb_eop': ('T',['tick'],[3],[I('idle','STREAK',step='tick')]),
    'i2c_ack': ('T',['fall','us','credit'],[200,12],[
        I('timeout','TIMEOUT','fall','us','credit','setup','nack'),
        I('setup','DELAY',param=1,yes='release',emit=1),
        I('release','WAIT','fall',yes='timeout',emit=2),
        I('nack','WAIT','fall',yes='timeout',emit=3)]),
    'i3c_phase': ('T',['request'],[3],[I('phase','DELAY','request')]),
    'i3c_tx': ('S',['send','fall','last_id','last_data','arm'],[8],[
        I('id','XFER','send','fall','last_id','barrier','id'),
        I('barrier','WAIT','arm',yes='private',emit=1),
        I('private','XFER','send','fall','last_data','release','private',param=3,emit=2),
        I('release','WAIT','arm',yes='private',emit=3)]),
    'rx': ('S',['go'],[0x0408],[I('recv','SHIFT','go')]),
    'count': ('T',['edge'],[],[I('credit','COUNT',step='edge',param=3)]),
}
