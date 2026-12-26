"""Reference compiler and transfer model for contiguous 1 KiB banks."""
from collections import deque
from pathlib import Path
import json
import sys


def segments(base, size):
    if base<0 or size<0 or base+size>2048:
        raise ValueError('address range')
    while size:
        bank,row=divmod(base,1024)
        n=min(size,1024-row)
        # bank, final, length minus one, row
        yield bank<<21 | int(size==n)<<20 | (n-1)<<10 | row
        base+=n
        size-=n


def transfer(words, banks, endpoint, payload=None):
    # One ordered stream. Drain the link before handing off a segment.
    fifo=deque()
    out=bytearray()
    cycle=moved=0
    for i,w in enumerate(words):
        bank,row,n=w>>21,w&1023,1+((w>>10)&1023)
        assert row+n<=1024 and (w>>20)&1 == (i==len(words)-1)
        local=banks[bank]
        sent=received=0
        while received<n:
            cycle+=1
            if fifo and cycle%7 not in (1,2,3):
                byte=fifo.popleft()
                if payload is not None:
                    local[row+received]=byte
                out.append(byte)
                received+=1
            if sent<n and len(fifo)<2 and cycle%5:
                byte=local[row+sent] if payload is None else payload[len(out)+len(fifo)]
                fifo.append(byte)
                moved+=int(bank!=endpoint)
                sent+=1
        assert not fifo
    return out,moved


def test(root):
    files=list(root.glob('compiled*sw/*.mesh.json'))
    assert files
    total=cross=0
    for path in files:
        for buf in json.loads(path.read_text()).get('dma_buffers',{}).values():
            base,n=buf['base'],buf['bytes']
            words=list(segments(base,n))
            total+=1
            cross+=len(words)==2
            for endpoint in range(2):
                banks=[bytearray(1024),bytearray(1024)]
                data=bytes((j*13+j//256)&255 for j in range(n))
                _,a=transfer(words,banks,endpoint,data)
                host=b''.join(banks)
                assert host==bytes(base)+data+bytes(2048-base-n)
                for j in range(base,base+n):
                    banks[j>>10][j&1023]^=255
                got,b=transfer(words,banks,endpoint)
                assert got==bytes(x^255 for x in data)
                assert a==b==sum((j>>10)!=endpoint for j in range(base,base+n))
    print(len(files),'fixtures',total,'buffers',cross,'split')

if __name__=='__main__':
    test(Path(sys.argv[1]))
