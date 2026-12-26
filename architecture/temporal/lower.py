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

CONTRACT = 'mesh_3x4_temporal'
NATIVE = 'mesh_3x5_edgeio_d_grid15_dual'
BYTES = 896


def lower(v, interface):
    def bits(offset, width):
        return (v >> offset) & ((1 << width)-1)

    def arrival(p, k):
        d = next(i for i, lanes in enumerate(old.LANES) if k in lanes)
        if not old.linked(p, d^1):
            if d == 0:
                raise ValueError('word event')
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
        sel = bits(512*c+192+5*i,5)
        if sel<2 or sel>=20:
            return sel
        if sel<6:
            return (str(c),sel-2)
        return arrival(old.POSITION[c],sel-6)

    def words(c,n):
        return [bits(512*c+368+16*j,16) for j in range(n)]

    if interface.get('contract') != NATIVE or interface.get('logic_format')!='lut30-paired-v2':
        raise ValueError('wrong input ABI')
    if bits(329*8,5):
        raise ValueError('page stream')
    endpoints = [bits(7680+off,4) for off in (113,109,121,117)]
    if not bits(7805,1):
        endpoints[2:] = [15,15]
    home = {}
    for i,c in enumerate(endpoints):
        if c!=15:
            if old.KINDS[c]!='shifter' or home.setdefault(c,i//2)!=i//2:
                raise ValueError('endpoint conflict')
    actors = []
    sources = {}
    timers = {}
    serial = {}
    for c, kind in enumerate(old.KINDS):
        if kind=='logic':
            lut = bits(512*c+368,144) | bits(512*c+48,144)<<144 | bits(512*c+312,56)<<288
            if lut:
                inputs = tuple((str(k),sink(c,k)) for k in range(8))
                actors.append(Actor(str(c),'L',events=inputs,lut=lut))
                sources[c] = [src for _,src in inputs]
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
    fused=set()
    flags=[0]*4
    for c,(frame,step,port,burst,coder,extra,data) in serial.items():
        if burst or coder or extra or data:
            raise ValueError('extended frame')
        start,advance,sample,abort,din,end=sources[c]
        if abort or end:
            raise ValueError('serial control')
        side=home.get(c)
        if side is None:
            raise ValueError('host mailbox')
        tx,rx=endpoints[2*side:2*side+2]
        op='XFER' if tx==c else 'SHIFT'
        args=(8,)
        if frame in (0x8297,0x297) and step in (2,130):
            if not isinstance(advance,tuple):
                raise ValueError('missing private clock')
            t=int(advance[0])
            first,period,mode,_=timers[t]
            if (mode or advance[1] or sum(uses[str(t),k] for k in range(4))!=1 or
                    sources[t] != [(str(c),3) if tx==c else start,(str(c),1),0] or
                    not 0<period<256 or not 0<first<256):
                raise ValueError('nonprivate pace')
            fused.add(t)
            advance=0
            if tx==c:
                flags[2*side]=0x30
                if not start:
                    start=1
                args=(period<<8|10,)
            else:
                flags[2*side+1]=0x50
                args=(period<<8|42,0,first+1)
        elif frame!=0x1007 or step!=258 or port!=0x1841:
            raise ValueError(f'frame {frame:#x}')
        if tx==c and rx==15:
            flags[2*side+1]|=32
        actors.append(Actor(str(c),'S',(Step('frame',op,'start','advance'),),args,
                      (('start',start),('advance',advance)),data=din,sample=sample,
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
        elif mode==4:
            actors.append(Actor(str(c),'T',(Step('count','COUNT',step='edge',param=0 if first else 3),),
                                (first,), (('edge',start),),clear=aux,exports=('level','pulse0')))
        else:
            raise ValueError(f'timer mode {mode}')
    raw,placement=compile_array(actors)
    image=bytearray(BYTES)
    image[:len(raw)]=raw
    for pos,c,index in pads:
        io=(io & ~(63<<pos)) | (2+4*placement[str(c)]+index)<<pos
    image[856:886]=io.to_bytes(30,'little')
    for i,c in enumerate(endpoints):
        image[852+i]=flags[i] | (placement[str(c)]+1 if c!=15 else 0)
    result=deepcopy(interface)
    result["dma_buffers"]=allocate(interface.get("dma_buffers",{}))
    result.update(contract=CONTRACT,params=dict(CFG_BITS=BYTES*8,ROWS=3,COLS=4),
                  placement=placement)
    result['fabric'].update(switches=12,aux_crc_bits=0)
    for fn in result.get('functions',{}).values():
        for inst in fn['steps']:
            if 'cell' in inst:
                inst['cell']=placement[str(inst['cell'])]
            if 'flag' in inst and inst['flag']<60:
                c,k=divmod(inst['flag'],4)
                inst['flag']=4*placement[str(c)]+k
    return image,result


def emit(path, out):
    words=path.read_text().split()
    if len(words)!=277:
        raise ValueError('invalid native image size')
    v=sum(int(w,16)<<(32*i) for i,w in enumerate(words))
    data,meta=lower(v,json.loads(path.with_suffix('.mesh.json').read_text()))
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
                emit(src.parent/'target'/(src.stem+'.'+NATIVE+'.hex'),args.out)
        else:
            emit(path,args.out)


if __name__=='__main__':
    main()
