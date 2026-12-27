"""Lower native Spatial images to the GRID12 instruction and routing ABI."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from architecture import fabric as old
from architecture.grid12.compiler import phases
from architecture.grid12.compiler.buffers import allocate
from architecture.grid12.compiler.mapping import Actor
from architecture.grid12.compiler.dependencies import check_streams
from architecture.grid12.interconnect.fabric import TILES, forward
from architecture.grid12.pe.isa import Step
from architecture.grid12.compiler.packing import guard_receiver, pack_samples

CONTRACT = 'mesh_3x4_temporal'
REVISION = 3  # Ordered complete stream, including zero bytes.
NATIVE = 'mesh_3x5_edgeio_d_grid15_dual'
BYTES = 896


def lower(v, interface, profile=None):
    def bits(offset, width):
        return (v >> offset) & ((1 << width)-1)

    def arrival(p, k):
        d = next(i for i, lanes in enumerate(old.LANES) if k in lanes)
        if not old.linked(p, d^1):
            if d == 0:
                return (36,50,51)[k]
            return 0
        prev = p-old.STEP[d]
        cell = old.OWNER[prev]
        if bits(512*cell,32) & old.injection_mask(prev) & (3 << (2*k)):
            link=bits(512*cell+2*k,2)
            if link==1 and prev in (old.MAIN,old.AUX):
                return 56 if prev==old.MAIN else 57
            if prev==old.MAIN and link==3 and bits(3408,16)==0x42f:
                return 58
            raise ValueError('coded event')
        code = bits(8*old.BASE[prev]+4*old.active(prev).index(k), 3 if d<2 else 4)
        if code in (0,15):
            return 0
        if code <= 4:
            return (str(cell),code-1)
        return arrival(prev,forward(d)[code-5])

    def sink(c, i):
        return source(c,bits(512*c+192+5*i,5))

    def source(c,sel):
        if sel<2 or sel>=20:
            return sel
        if sel<6:
            return (str(c),sel-2)
        return arrival(old.POSITION[c],sel-6)

    def words(c,n):
        return [bits(512*c+368+16*j,16) for j in range(n)]

    if interface.get('contract') != NATIVE or interface.get('logic_format')!='lut30-paired-v2':
        raise ValueError('wrong input ABI')
    pages=[c for i,c in enumerate((6,7,9,10,13)) if bits(329*8+i,1)]
    endpoints = [bits(7680+off,4) for off in (113,109,121,117)]
    if not bits(7805,1):
        endpoints[2:] = [15,15]
    home = {}
    for i,c in enumerate(endpoints):
        if c!=15:
            if old.KINDS[c]!='shifter' or home.setdefault(c,i//2)!=i//2:
                raise ValueError('endpoint conflict')
    if pages:
        if len(pages)!=2 or endpoints[3] not in pages or endpoints[1] in pages:
            raise ValueError('invalid page assignment')
        pages.remove(endpoints[3])
        home[pages[0]]=1
    actors = []
    sources = {}
    timers = {}
    serial = {}
    logic = {}
    for c, kind in enumerate(old.KINDS):
        if kind=='logic':
            lut = bits(512*c+368,144) | bits(512*c+48,144)<<144 | bits(512*c+312,56)<<288
            if lut:
                logic[c]=lut
                sources[c]=[sink(c,k) for k in range(8)]
        elif kind=='timer' and any(words(c,4)):
            timers[c]=words(c,4)
            sources[c]=[sink(c,i) for i in range(3)]
        elif kind=='shifter' and any(words(c,7)):
            serial[c]=words(c,7)
            sources[c]=[sink(c,i) for i in range(6)]
    uses=Counter(x for ss in sources.values() for x in ss)
    io=bits(996*8,240)
    pads=[]
    for j in range(6):
        off=80*(j//2)
        if io >> (off+40+6*(j%2)) & 1:
            for k in range(2):
                pos=off+52+12*(j%2)+6*k
                sel=(io>>pos)&63
                if sel>=2:
                    cell, index=divmod(sel-2,4)
                    uses[str(cell),index]+=1
                    pads.append((pos,cell,index))
    writes = {step['cell'] for fn in interface.get('functions',{}).values()
              for step in fn['steps'] if step.get('op')=='param'}
    packed, aliases = pack_samples(timers,serial,sources,uses,writes | set(home))
    # Adjacent thresholds of the same saturated streak share one decrementer.
    for hi,(n,_,mode,_) in timers.items():
        if hi in writes or mode not in (5,6) or n<2:
            continue
        for lo,args in timers.items():
            if (args==[n-1,1,mode,0] and lo not in writes and sources[hi]==sources[lo]
                    and not uses[str(lo),1] and (str(hi),0) not in aliases):
                aliases[str(lo),0]=(str(hi),2)
    def event_number(pin):
        if not isinstance(pin,int) or pin not in range(20,32):
            return None
        unit,index=divmod(pin-20,4)
        field=io>>(80*unit+10*index)
        if (field>>3)&3==3 and not field & 256:
            return field & 3
        return None
    pairs=dict(phases.delay_pairs(timers,sources,uses,interface.get('functions',{}),writes,event_number))
    intervals={first:timers[second][0] for first,second in pairs.items()}
    for first,second in pairs.items():
        aliases[str(second),0]=(str(first),1)
    def resolve(ref):
        return aliases.get(ref,ref)
    if packed:
        actors.append(packed)
    for name,_ in aliases:
        timers.pop(int(name),None)
        serial.pop(int(name),None)
    sources={c:list(map(resolve,pins)) for c,pins in sources.items()}
    # Two serial actors on the west island consume a flexible site.
    # Give an independent reader to the east DMA when both F sites must time.
    move_reader = (len(timers)>4 and endpoints[0]!=15 and endpoints[1]!=15
                   and endpoints[0]!=endpoints[1] and endpoints[2]==15)
    if move_reader:
        endpoints[2],endpoints[0]=endpoints[0],15
        home[endpoints[2]]=1
        sources={c:[37 if x==36 else x for x in pins] for c,pins in sources.items()}
    for c,lut in logic.items():
        inputs=tuple((str(k),pin) for k,pin in enumerate(sources[c]))
        actors.append(Actor(str(c),'L',events=inputs,lut=lut))
    fused=set()
    formats={}
    delimiter=0
    checksum=0
    header=0
    check_header=False
    uart_pace = {}
    live_frames={step['cell'] for f in interface.get('functions',{}).values()
                 for step in f['steps'] if step.get('reg')=='frame'}

    # Native registered constants settle before the first serial word.
    def constant(ref, value):
        if not isinstance(ref,tuple):
            return ref==value
        tile,k=ref
        lut=logic.get(int(tile)) if tile.isdigit() else None
        return (lut is not None and not (lut>>240 & 0xff) and not lut>>343
                and (lut>>(30*k)) & 0x1c00ffff == value*0xffff)

    for c,(frame,step,port,burst,coder,extra,data) in serial.items():
        coded_tx=(frame,step,port,burst,coder)==(7,2,0x801,0x60,0xc000)
        coded_rx=(frame,step,port,burst,coder)==(7,130,0x3041,0x2022,32)
        nrzi_rx=(frame,step,port,burst,coder) in ((7,130,0x3041,0x2022,62),(7,130,0x1041,0x2022,62))
        nrzi_tx=(frame,step,port,burst,coder) in ((7,2,0x801,0x60,30),(7,2,0x801,0x60,0x201e))
        inline=(frame,step,port,burst,coder)==(15,2,1,0,16)
        if (frame,step,port,burst,coder,extra)==(7,130,0x41,0x1a2,62,512):
            # A redundant header decoder may observe the same accepted bytes.
            primary=endpoints[1]
            if (primary not in serial or serial[primary][4]!=coder or
                    any(sources[c][i]!=sources[primary][i] for i in (0,1,4,5)) or
                    any(uses[str(c),i] for i in range(4))):
                raise ValueError('incompatible header decoder')
            continue
        start,advance,sample,abort,din,end=sources[c]
        plain = not (coder or extra or data)
        byte_tx = (frame in (0x8007,0x9007) and (step,port,burst)==(2,0x801,0x60))
        byte_rx = (frame,step,port,burst)==(0x1007,130,0x1041,0x20)
        continuous = plain and not abort and not end and (byte_tx or byte_rx)
        late = plain and (frame,step,port,burst)==(0x1007,0x1002,0x1841,0)
        uart_packet = (frame,step,port,burst)==(0x697,130,0x1041,0x22)
        sdr_packet = (frame,step,port,burst)==(0x1807,130,0x1041,0x1a2)
        checked = plain and (uart_packet or sdr_packet) and constant(end,1)
        duplex = (plain and (frame,step,port,burst)==(7,258,0x1840,0x1e2)
                  and not start and constant(end,0))
        equal_tx = ((frame,step,port,coder)==(0x9007,2,0x801,0x1ec5)
                    and burst in (0x60,0x1e0) and not (end or extra or data))
        counted_rx = (plain and (frame,step,port,burst)==(0x1007,130,0x1041,0x22)
                      and not (sample or abort) and isinstance(end,tuple)
                      and end[1]==0 and end[0].isdigit() and int(end[0]) in timers
                      and timers[int(end[0])][2]==4)
        if equal_tx:
            if (checksum or c!=endpoints[0] or bits(3408,16)!=0x4e or
                    bits(3312,32)>=1<<15 or any(uses[str(c),k] for k in (0,1))):
                raise ValueError('unsupported equal-run CRC link')
            checksum=(bits(3312,15)<<17) | (0x20<<64)
        elif nrzi_rx:
            if data or extra & ~0x1e00:
                raise ValueError('unsupported receive check')
            shape=bits(6*512+240+96,16)
            if checksum and (shape == 0x77 or port & 0x2000):
                raise ValueError('multiple streams require the shared CRC engine')
            if shape==0x6f and port & 0x2000:
                checksum=(bits(6*512+240,16)<<16 | bits(6*512+272,16)<<48 |
                          (96 | (extra>>9))<<64)
            elif shape in (0x77,0x6f):
                # A 24-bit x^24+1 syndrome over three octets is equality
                # against the complemented residue after bit reversal.
                if check_header:
                    raise ValueError('multiple streams require the header comparator')
                main=shape==0x77
                poly=bits(3312,32) if main else bits(4*512+64,32)>>8
                if poly!=1:
                    raise ValueError('unsupported header polynomial')
                residue=bits(3344,24) if main else bits(4*512+128+8,24)
                header=int(f'{residue^0xffffff:024b}'[::-1],2)
                check_header=True
                if main:
                    checksum=bits(4*512+64,32) | bits(4*512+128,32)<<32 | (96|extra>>9)<<64
            else:
                raise ValueError('unsupported serial checksum')
        elif nrzi_tx:
            if coder & 0x2000:
                if checksum:
                    raise ValueError('multiple streams require the shared CRC engine')
                checksum=(bits(3312,16)<<16) | (160|extra>>9)<<64
        elif inline or continuous or checked or duplex or counted_rx:
            pass
        elif coded_tx or coded_rx:
            if checksum or data or extra & ~0x1e00 or bits(6*512+240+96,16)!=0x7f:
                raise ValueError('unsupported checksum parameters')
            if c!=endpoints[int(coded_rx)]:
                raise ValueError('checksum requires primary stream')
            checksum=bits(6*512+240,64) | ((128 if coded_tx else 64) | (extra>>9))<<64
        elif burst not in (0,384,0x2022,0x1a2) or coder or extra or data:
            raise ValueError('extended frame')
        if (abort and not burst) or (end and not burst & 32):
            raise ValueError('serial control')
        side=home.get(c)
        transmitting=bool(port & 2048)
        receiving=bool(port & 4096)
        op='XFER' if transmitting else 'SHIFT'
        fmt=0 if receiving else 64
        args=(8,)
        if late:
            args=(8,0,0x400)
        elif checked and sdr_packet:
            fmt|=4
            args=(9,)
        elif duplex:
            start=1
            fmt|=1
            args=(8,0,0x8200)
        elif continuous:
            fmt |= int(not (frame & 0x1000))
        elif coded_tx or coded_rx or nrzi_rx or nrzi_tx or inline:
            fmt|=1
        elif frame in (0x8297,0x297,0x8697,0x697) and step in (2,130):
            if not isinstance(advance,tuple):
                raise ValueError('missing private clock')
            t=int(advance[0])
            first,period,mode,_=timers[t]
            private = (
                not mode and not advance[1] and sum(uses[str(t), k] for k in range(4)) == 1
                and sources[t] == [(str(c), 3) if transmitting else start, (str(c), 1), 0]
                and 0 < period < 256 and 0 < first < 256 and t not in writes
            )
            if private:
                fused.add(t)
                advance = 0
            elif transmitting:
                # Keep shared pacing on the event network. Zero selects
                # the routed advance input instead of the local divider.
                period = 0
            else:
                raise ValueError('nonprivate receive pace')
            parity=bool(frame & 0x400)
            width=10+int(parity)
            if transmitting:
                fmt|=3 | (16 if parity else 0)
                if not start:
                    start=1
                uart_pace[c] = period
                args=(period<<8|width,)
            else:
                fmt|=1 | (8 if parity else 4)
                args=(period<<8|32|width,0,first+1)
        elif (frame,step,port)==(7,2,0x800):
            start=1
            fmt|=1
        elif frame in (7, 0x1007) and step == 130 and port == 0x1041:
            fmt |= int(not (frame & 0x1000))
            args = (8,)
        elif frame in (0x9007,0xb007) and step==2 and port==0x801:
            args=(8 | ((frame>>7)&64),)
        elif frame==0x9287 and step==2 and port==0x801:
            args=(9,)
            fmt|=16
        elif frame==0x8aa7 and step==2 and port==0x800:
            args=(12,)
            fmt|=1|2|8|16|32
            start=1
        elif frame==0xa97 and step==130:
            fmt|=9
            args=(11,)
        elif frame in (0x1007,0x7007,7) and step in (2,258) and port in (0x1841,0x801):
            args=(8 | (frame>>7 & 0xc0),)
            if not frame & 0x1000:
                fmt|=1
        else:
            raise ValueError(f'frame {frame:#x}')
        if nrzi_tx:
            args=(8,0,0xb000)
        elif inline:
            args=(16,int(f'{data:016b}'[::-1],2),0x2800)
        elif coded_tx:
            args=(8,0,0xc000)
        elif coded_rx or nrzi_rx:
            args=(8,0,0xb000 if nrzi_rx else 0x8000)
            abort=end
            delimiter=end
        elif equal_tx:
            args=(8,0,0x8100)
        elif counted_rx:
            sample=end
            args=(8,0,0x8200)
        elif checked or duplex:
            if c!=endpoints[1] or delimiter:
                raise ValueError('packet metadata requires the primary writer')
            delimiter=0x42 if duplex else 0x40 | int(sdr_packet)
        elif continuous:
            args=(8,0,0x8200 if byte_tx else 0x8000)
        elif burst & 32:
            if end not in range(20,32) or (abort and abort!=end):
                raise ValueError('unsupported burst delimiter')
            args=(args[0],0,0x8000)
            abort=end
            if receiving:
                if c!=endpoints[1] or delimiter:
                    raise ValueError('packet requires the primary writer')
                delimiter=16|(end-20)
        formats[c]=fmt | (128 if c in live_frames else 0)
        separate_done = coded_tx or nrzi_rx or duplex or counted_rx or (continuous and byte_tx)
        actors.append(Actor(str(c),'S',(Step('frame',op,'start','advance',param=3 if c in live_frames else 0),),args,
                      (('start',start),('advance',advance)),clear=abort,data=din,sample=sample,
                      exports=('pulse0','pulse1' if separate_done else 'pulse0','serial','active'),island=side))
    for c,(first,period,mode,phase) in timers.items():
        if c in fused:
            continue
        start,stop,aux=sources[c]
        if c in intervals:
            actors.append(phases.delay_actor(str(c), start, first, intervals[c]))
        elif mode in (0,3):
            steps=(Step('clock','CLOCK','start'),) if first==period else (
                Step('first','CLOCK','start',yes='repeat'), Step('repeat','CLOCK',param=1))
            actors.append(Actor(str(c),'T',steps,(first,period,phase),(('start',start),),
                                clear=stop,data=aux if mode==0 else 0,sample=aux if mode==3 else 0,
                                exports=('pulse0','level','rise','fall')))
        elif mode in (4,5,6):
            op='COUNT' if mode==4 else 'STREAK'
            inst=Step('count',op,step='edge',param=3 if c in writes or not first else 0)
            actors.append(Actor(str(c),'T',(inst,),(first,0x8000 if mode==6 else 0), (('edge',start),),
                                clear=aux,data=stop,exports=('level','pulse0','near')))
        else:
            raise ValueError(f'timer mode {mode}')
    burst_cfg = (profile or {}).get('offset_burst')
    if burst_cfg:
        if move_reader or any(interface['streams'][burst_cfg[key]]['port'] != port
                               for key,port in [('receive','writer'),('transmit','reader')]):
            raise ValueError('offset burst requires paired primary streams')
        guard_receiver(actors,str(endpoints[1]))
    candidates = phases.schedules(actors, endpoints, interface, pairs, event_number, uses)
    raw, placement, schedule = phases.place(candidates)
    image=bytearray(BYTES)
    image[:len(raw)]=raw
    image[310]=bits(1105*8,5) | (check_header<<5)
    image[311:314]=header.to_bytes(3,'little')
    if check_header:
        image[290:292]=bytes((bits(7752,8),bits(7768,8)))
    image[295:304]=checksum.to_bytes(9,"little")
    def tap(ref):
        name,index=schedule.route(resolve(ref))
        return 4*placement[name]+index
    image[294]=(128 | tap(delimiter)) if isinstance(delimiter,tuple) else delimiter
    if bits(3408,16)==0x42f:
        if checksum:
            raise ValueError('direct and streamed CRC cannot share the engine')
        # In direct mode, four static event routes drive the same LFSR
        # used by the buffered streams. The old north tap selects a lane.
        control=0
        for i in range(4):
            sel=bits(3*512+64+5*i,5)
            ref=arrival(old.NORTH_TAP-old.COLS,sel+4) if 2<=sel<6 else source(3,sel)
            if not isinstance(ref,tuple):
                raise ValueError('invalid direct CRC source')
            control|=tap(ref)<<(6*i)
        image[295:304]=((bits(3312,16)<<16) | (0xe0<<64)).to_bytes(9,'little')
        image[314:317]=control.to_bytes(3,'little')
    for pos,c,index in pads:
        io=(io & ~(63<<pos)) | (2+tap((str(c),index)))<<pos
    image[856:886]=io.to_bytes(30,'little')
    for i,c in enumerate(endpoints):
        image[852+i]=placement[str(c)]+1 if c!=15 else 0
    if pages:
        image[855]|=(placement[str(pages[0])]+1)<<4
    for c,fmt in formats.items():
        image[64*placement[str(c)]+33]=fmt
    if bits(7680,4)==7:
        # The primary stream filter occupies four unused bytes on the first
        # serial site of the west island. Selectors address physical PE taps.
        gate=source(6,bits(512*6+64,5))
        if not isinstance(gate,tuple) or bits(7680+105,4)!=2:
            raise ValueError('unsupported word filter')
        dynamic=bits(7807,1)
        capture,index=divmod(bits(7680+117,6),4)
        image[290:294]=bytes((bits(7752,8),bits(7768,8),64|tap(gate),
                              64|tap((str(capture),index)) if dynamic else 0))
    result=deepcopy(interface)
    buffers=result.get('dma_buffers',{})
    if move_reader:
        if 'reader' in buffers:
            buffers['reader2']=buffers.pop('reader')
        for stream in result.get('streams',{}).values():
            if stream.get('port')=='reader':
                stream['port']='reader2'
    result["dma_buffers"]=allocate(buffers)
    if pages:
        result['dma_buffers']['writer2']['base']=1536
        if any(name!='writer2' and buf['base']+buf['bytes']>1536
               for name,buf in result['dma_buffers'].items()):
            raise ValueError('page allocation overlap')
    check_streams(image,result['dma_buffers'])
    result.update(contract=CONTRACT,layout=TILES,revision=REVISION,params=dict(CFG_BITS=BYTES*8,ROWS=3,COLS=4),
                  placement=placement)
    result['fabric'].update(switches=12,aux_crc_bits=0)
    for stream in result.get('streams',{}).values():
        if 'cell' in stream:
            stream['cell']=placement[str(stream['cell'])]
    for fn in result.get('functions',{}).values():
        for inst in fn['steps']:
            if inst.get('reg')=='frame':
                frame=inst['value']
                cell = inst['cell']
                if cell in uart_pace:
                    if frame not in (0x8297, 0x8697):
                        raise ValueError('unsupported runtime UART format')
                    width = 10 + int(bool(frame & 0x400))
                    inst.update(addr=0, reg='descriptor', value=uart_pace[cell] << 8 | width)
                elif not isinstance(frame,int) or frame & 0x6ff8:
                    raise ValueError('unsupported runtime frame format')
                else:
                    inst.update(addr=0,reg='descriptor',value=(frame&7)+1)
            if 'cell' in inst:
                inst['cell']=placement[str(inst['cell'])]
            if 'flag' in inst and inst['flag']<60:
                c,k=divmod(inst['flag'],4)
                name,index=schedule.flag(resolve((str(c),k)))
                inst['flag']=4*placement[name]+index
    if burst_cfg:
        steps=result['functions'][burst_cfg['function']]['steps']
        updates=[step for step in steps if step.get('reg')=='descriptor'
                 and step['cell']==placement[str(endpoints[0])]]
        if len(updates)!=1 or updates[0]['value']!=8:
            raise ValueError('expected a single 8-bit frame update')
        updates[0]['value']=32 | 9
        steps.append(dict(op='param',cell=placement['samples'],reg='flags',
                          addr=0,value=0x44,tile='samples'))
    return image,result


def emit(path, out, profile=None):
    words=path.read_text().split()
    if len(words)!=277:
        raise ValueError('invalid native image size')
    v=sum(int(w,16)<<(32*i) for i,w in enumerate(words))
    data,meta=lower(v,json.loads(path.with_suffix('.mesh.json').read_text()),profile)
    stem=path.name.removesuffix('.'+NATIVE+'.hex')+'.'+CONTRACT
    mode=8 if meta.get('narrow') else 0
    def write(addr,value):
        return dict(op='write',addr=addr,value=value)
    load=[write(8192,mode|6)]
    if mode:
        load[0]['link']='nibble'
    load.extend(write(4096+i,x) for i,x in enumerate(data))
    load.extend([write(8192,mode),dict(op='poll',addr=8193,mask=128,tries=16)])
    seq=dict(format='spatial.load.v1',contract=CONTRACT,layout=TILES,revision=REVISION,config_bits=8*len(data),
             narrow=bool(mode),load=load,pe_held=[],run=[dict(write(8192,mode|1),what='run')])
    out.mkdir(parents=True,exist_ok=True)
    (out/(stem+'.hex')).write_text(''.join(data[i:i+4][::-1].hex()+'\n' for i in range(0,len(data),4)))
    for key,obj in [('mesh',meta),('load',seq)]:
        (out/(stem+'.'+key+'.json')).write_text(json.dumps(obj,indent=2)+'\n')
    shutil.copyfile(path.with_suffix('.plan.json'),out/(stem+'.plan.json'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend',default='spatial')
    parser.add_argument('out',type=Path)
    parser.add_argument('inputs',type=Path,nargs='+')
    args=parser.parse_args()
    for path in args.inputs:
        if path.suffix=='.spt':
            with TemporaryDirectory() as wd:
                src=Path(shutil.copy(path,wd))
                subprocess.run([args.frontend,'build',src],check=True)
                options=path.with_suffix('.temporal.json')
                profile=json.loads(options.read_text()) if options.exists() else None
                emit(src.parent/'target'/(src.stem+'.'+NATIVE+'.hex'),args.out,profile)
        else:
            emit(path,args.out)


if __name__=='__main__':
    main()
