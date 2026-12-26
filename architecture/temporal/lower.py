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
from .buffers import allocate
from .compiler import Actor, compile_array
from .fabric import forward
from .isa import Step
from .packing import guard_receiver, pack_samples

CONTRACT = 'mesh_3x4_temporal'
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
    live_frames={step['cell'] for f in interface.get('functions',{}).values()
                 for step in f['steps'] if step.get('reg')=='frame'}
    for c,(frame,step,port,burst,coder,extra,data) in serial.items():
        if burst not in (0,384,0x2022,0x1a2) or coder or extra or data:
            raise ValueError('extended frame')
        start,advance,sample,abort,din,end=sources[c]
        if (abort and not burst) or (end and not burst & 32):
            raise ValueError('serial control')
        side=home.get(c)
        transmitting=bool(port & 2048)
        receiving=bool(port & 4096)
        op='XFER' if transmitting else 'SHIFT'
        fmt=0 if receiving else 64
        args=(8,)
        if frame in (0x8297,0x297,0x8697,0x697) and step in (2,130):
            if not isinstance(advance,tuple):
                raise ValueError('missing private clock')
            t=int(advance[0])
            first,period,mode,_=timers[t]
            if (mode or advance[1] or sum(uses[str(t),k] for k in range(4))!=1 or
                    sources[t] != [(str(c),3) if transmitting else start,(str(c),1),0] or
                    not 0<period<256 or not 0<first<256):
                raise ValueError('nonprivate pace')
            fused.add(t)
            advance=0
            parity=bool(frame & 0x400)
            width=10+int(parity)
            if transmitting:
                fmt|=3 | (16 if parity else 0)
                if not start:
                    start=1
                args=(period<<8|width,)
            else:
                fmt|=1 | (8 if parity else 4)
                args=(period<<8|32|width,0,first+1)
        elif frame==0x1007 and step==130 and port==0x1041:
            args=(8,)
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
        if burst & 32:
            if end not in range(20,32) or (abort and abort!=end):
                raise ValueError('unsupported burst delimiter')
            args=(args[0],0,0x8000)
            abort=end
            if receiving:
                if c!=endpoints[1] or delimiter:
                    raise ValueError('packet requires the primary writer')
                delimiter=16|(end-20)
        formats[c]=fmt | (128 if c in live_frames else 0)
        actors.append(Actor(str(c),'S',(Step('frame',op,'start','advance',param=3 if c in live_frames else 0),),args,
                      (('start',start),('advance',advance)),clear=abort,data=din,sample=sample,
                      exports=('pulse0','pulse0','serial','active'),island=side))
    for c,(first,period,mode,phase) in timers.items():
        if c in fused:
            continue
        start,stop,aux=sources[c]
        if mode==0 and not aux:
            steps=(Step('clock','CLOCK','start'),) if first==period else (
                Step('first','CLOCK','start',yes='repeat'), Step('repeat','CLOCK',param=1))
            actors.append(Actor(str(c),'T',steps,(first,period,phase),(('start',start),),
                                clear=stop,exports=('pulse0','level','rise','fall')))
        elif mode in (4,5):
            op='COUNT' if mode==4 else 'STREAK'
            inst=Step('count',op,step='edge',param=3 if c in writes or not first else 0)
            actors.append(Actor(str(c),'T',(inst,),(first,), (('edge',start),),
                                clear=aux,data=stop,exports=('level','pulse0')))
        else:
            raise ValueError(f'timer mode {mode}')
    burst_cfg = (profile or {}).get('offset_burst')
    if burst_cfg:
        if move_reader or any(interface['streams'][burst_cfg[key]]['port'] != port
                               for key,port in [('receive','writer'),('transmit','reader')]):
            raise ValueError('offset burst requires paired primary streams')
        guard_receiver(actors,str(endpoints[1]))
    raw,placement=compile_array(actors)
    image=bytearray(BYTES)
    image[:len(raw)]=raw
    image[294]=delimiter
    def tap(ref):
        name,index=resolve(ref)
        return 4*placement[name]+index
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
    result.update(contract=CONTRACT,params=dict(CFG_BITS=BYTES*8,ROWS=3,COLS=4),
                  placement=placement)
    result['fabric'].update(switches=12,aux_crc_bits=0)
    for stream in result.get('streams',{}).values():
        if 'cell' in stream:
            stream['cell']=placement[str(stream['cell'])]
    for fn in result.get('functions',{}).values():
        for inst in fn['steps']:
            if inst.get('reg')=='frame':
                frame=inst['value']
                if not isinstance(frame,int) or frame & 0x6ff8:
                    raise ValueError('unsupported runtime frame format')
                inst.update(addr=0,reg='descriptor',value=(frame&7)+1)
            if 'cell' in inst:
                inst['cell']=placement[str(inst['cell'])]
            if 'flag' in inst and inst['flag']<60:
                c,k=divmod(inst['flag'],4)
                inst['flag']=tap((str(c),k))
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
    load.extend(write(4096+i,x) for i,x in enumerate(data) if x)
    load.extend([write(8192,mode),dict(op='poll',addr=8193,mask=128,tries=16)])
    seq=dict(format='spatial.load.v1',contract=CONTRACT,config_bits=8*len(data),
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
