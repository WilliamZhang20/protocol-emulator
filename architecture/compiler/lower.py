"""Schedule and place unbound protocol programs on GRID12."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil

from architecture.compiler import phases, islands
from architecture.compiler.buffers import allocate
from architecture.compiler.mapping import Actor
from architecture.compiler.dependencies import check_streams
from architecture.interconnect.fabric import TILES, IO_EVENTS, IO_SITES
from architecture.pe.isa import Step
from architecture.compiler.packing import guard_receiver, pack_samples

from architecture.compiler.image import BYTES, CONTRACT, REVISION, load_sequence
from architecture.compiler.program import programs


def lower_program(program, interface, profile=None):
    """Schedule a logical program using the GRID12 resource model."""
    actors = []
    sources, timers, serial, logic = (program.sources, program.timers.copy(),
                                     program.serial.copy(), program.logic)
    home, endpoints = program.ownership(), program.endpoints.copy()
    pages, pads, io, uses = program.pages, program.pads, program.io, program.consumers()
    writes = {step['cell'] for fn in interface.get('functions',{}).values()
              for step in fn['steps'] if step.get('op')=='param'}
    edge = islands.plan(program.islands, endpoints, pages) if program.islands and program.operation is None else None
    if edge:
        uses.update(edge.controls.values())
        writes.update(int(ref[0]) for ref in edge.controls.values()
                      if isinstance(ref,tuple) and str(ref[0]).isdigit())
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
        if not isinstance(pin,int) or pin not in IO_EVENTS:
            return None
        unit,index=divmod(IO_EVENTS.index(pin),4)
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
    move_reader = (not edge and len(timers)>4 and endpoints[0] is not None and endpoints[1] is not None
                   and endpoints[0]!=endpoints[1] and endpoints[2] is None)
    if move_reader:
        endpoints[2],endpoints[0]=endpoints[0],None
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
            if (checksum or c!=endpoints[0] or program.crc_mode!=0x4e or
                    program.crc_poly>=1<<15 or any(uses[str(c),k] for k in (0,1))):
                raise ValueError('unsupported equal-run CRC link')
            checksum=(program.crc_poly<<17) | (0x20<<64)
        elif nrzi_rx:
            if data or extra & ~0x1e00:
                raise ValueError('unsupported receive check')
            shape=program.crc_mode
            if checksum and (shape == 0x77 or port & 0x2000):
                raise ValueError('multiple streams require the shared CRC engine')
            if shape==0x6f and port & 0x2000:
                checksum=((program.crc_poly & 0xffff)<<16 | (program.crc_residue & 0xffff)<<48 |
                          (96 | (extra>>9))<<64)
            elif shape in (0x77,0x6f):
                # A 24-bit x^24+1 syndrome over three octets is equality
                # against the complemented residue after bit reversal.
                if check_header:
                    raise ValueError('multiple streams require the header comparator')
                main=shape==0x77
                poly=program.crc_poly if main else program.aux_poly>>8
                if poly!=1:
                    raise ValueError('unsupported header polynomial')
                residue=(program.crc_residue & 0xffffff) if main else program.aux_residue >> 8
                header=int(f'{residue^0xffffff:024b}'[::-1],2)
                check_header=True
                if main:
                    checksum=program.aux_poly | program.aux_residue<<32 | (96|extra>>9)<<64
            else:
                raise ValueError('unsupported serial checksum')
        elif nrzi_tx:
            if coder & 0x2000:
                if checksum:
                    raise ValueError('multiple streams require the shared CRC engine')
                checksum=((program.crc_poly & 0xffff)<<16) | (160|extra>>9)<<64
        elif inline or continuous or checked or duplex or counted_rx:
            pass
        elif coded_tx or coded_rx:
            if checksum or data or extra & ~0x1e00 or program.crc_mode!=0x7f:
                raise ValueError('unsupported checksum parameters')
            if c!=endpoints[int(coded_rx)]:
                raise ValueError('checksum requires primary stream')
            checksum=(program.crc_poly | program.crc_residue << 32) | ((128 if coded_tx else 64) | (extra>>9))<<64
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
            if end not in IO_EVENTS or (abort and abort!=end):
                raise ValueError('unsupported burst delimiter')
            args=(args[0],0,0x8000)
            abort=end
            if receiving:
                if c!=endpoints[1] or delimiter:
                    raise ValueError('packet requires the primary writer')
                delimiter=16|IO_EVENTS.index(end)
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
    if program.operation is not None:
        from architecture.compiler.operations import expand
        actors, io, pads, endpoints, formats = expand(program, interface, profile)
        if program.islands:
            edge = islands.plan(program.islands, endpoints, pages)
    burst_cfg = (profile or {}).get('offset_burst')
    if burst_cfg:
        if move_reader or any(interface['streams'][burst_cfg[key]]['port'] != port
                               for key,port in [('receive','writer'),('transmit','reader')]):
            raise ValueError('offset burst requires paired primary streams')
        guard_receiver(actors,str(endpoints[1]))
    if profile and "qualify_outputs" in profile:
        from architecture.compiler.outputs import qualify
        pads = qualify(actors, pads, io, profile["qualify_outputs"], resolve)
    candidates = phases.schedules(actors, endpoints, interface, pairs, event_number, uses)
    raw, placement, schedule = phases.place(candidates, edge)
    image=bytearray(BYTES)
    image[:len(raw)]=raw
    image[310]=program.flags | (check_header<<5)
    image[311:314]=header.to_bytes(3,'little')
    if check_header:
        image[290:292]=program.match_bytes
    image[295:304]=checksum.to_bytes(9,"little")
    def tap(ref):
        name,index=schedule.route(resolve(ref))
        return 4*placement[name]+index
    image[294]=(128 | tap(delimiter)) if isinstance(delimiter,tuple) else delimiter
    if program.crc_mode==0x42f:
        if checksum:
            raise ValueError('direct and streamed CRC cannot share the engine')
        control = sum(tap(ref) << (6*i) for i, ref in enumerate(program.crc_inputs))
        image[295:304]=(((program.crc_poly & 0xffff)<<16) | (0xe0<<64)).to_bytes(9,'little')
        image[314:317]=control.to_bytes(3,'little')
    for pos,c,index in pads:
        io=(io & ~(63<<pos)) | (2+tap((str(c),index)))<<pos
    image[856:896]=io.to_bytes(40,'little')
    for i,c in enumerate(endpoints):
        image[852+i]=placement[str(c)]+1 if c is not None else 0
    if pages:
        image[855]|=(placement[str(pages[0])]+1)<<4
    for c,fmt in formats.items():
        image[64*placement[str(c)]+33]=fmt
    if program.filter_gate is not None:
        capture = 64 | tap(program.filter_capture) if program.filter_capture else 0
        image[290:294] = program.match_bytes + bytes((64 | tap(program.filter_gate), capture))
    result=deepcopy(interface)
    buffers=result.get('dma_buffers',{})
    if move_reader:
        if 'reader' in buffers:
            buffers['reader2']=buffers.pop('reader')
        for stream in result.get('streams',{}).values():
            if stream.get('port')=='reader':
                stream['port']='reader2'
    result["dma_buffers"]=allocate(buffers, edge.direct if edge else ())
    if pages:
        result['dma_buffers']['writer2']['base']=1536
        if any(name!='writer2' and buf['base']+buf['bytes']>1536
               for name,buf in result['dma_buffers'].items()):
            raise ValueError('page allocation overlap')
    check_streams(image,result['dma_buffers'])
    result.update(contract=CONTRACT,layout=TILES,revision=REVISION,params=dict(CFG_BITS=BYTES*8,ROWS=3,COLS=4),
                  placement=placement)
    result['fabric'].update(switches=12,aux_crc_bits=0)
    if edge:
        result['fabric'].update(io_switches=list(IO_SITES), dma_switches=[4,7],
                                crc_switches=[8,11], direct_ports=sorted(edge.direct),
                                integrity_units=2)
        result['islands'] = deepcopy(program.islands)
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


def write_image(out, stem, data, meta, plan):
    seq = load_sequence(data, meta)
    out.mkdir(parents=True,exist_ok=True)
    (out/(stem+'.hex')).write_text(''.join(data[i:i+4][::-1].hex()+'\n' for i in range(0,len(data),4)))
    for key,obj in [('mesh',meta),('load',seq)]:
        (out/(stem+'.'+key+'.json')).write_text(json.dumps(obj,indent=2)+'\n')
    target = out / (stem + '.plan.json')
    if plan.is_file() and plan.resolve() != target.resolve():
        shutil.copyfile(plan, target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('programs', type=Path)
    args = parser.parse_args()
    for name, program, host, _ in programs(args.programs):
        stem = name + '.' + CONTRACT
        options = args.programs.with_name(name + '.temporal.json')
        profile = json.loads(options.read_text()) if options.is_file() else None
        data, meta = lower_program(program, host, profile)
        write_image(args.out, stem, data, meta, args.programs.with_name(stem + '.plan.json'))


if __name__ == '__main__':
    main()
