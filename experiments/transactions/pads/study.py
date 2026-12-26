"""GRID15 I/O experiments. Do not write experimental images into production."""
import argparse
import border
from pathlib import Path
import shutil
from architecture.fabric import OWNER

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PAIRS = [(0, 1), (2, 5), (3, 4)]
VARIANTS = ('northwest', 'local', 'shared', 'perimeter', 'routed', 'overlap', 'border', 'hybrid', 'pairs', 'full4', 'full16')


def mask(sites):
    return 3 | sum(15 << (2+4*OWNER[s]) for s in sites)


def reach(mode):
    if mode == 'perimeter':
        return list(map(mask, border.BORDER))
    if mode == 'hybrid':
        return [mask(range(r*5,r*5+5)) for r in range(3)] + [(1<<64)-1]*3
    return [(1<<64)-1]*6


def fields(v):
    for i in range(6):
        unit = v >> (996*8+80*(i//2))
        used = unit >> (40+6*(i%2)) & 1
        pair = unit >> (52+12*(i%2))
        yield (pair&63, pair>>6&63) if used else (0,0)


def pack(v, mode):
    if mode in ('local', 'northwest'):
        import local
        return local.pack_local(v, mode == 'northwest')
    pairs = list(fields(v))
    if mode == 'pairs':
        for i,j in PAIRS:
            a,b = pairs[i][1], pairs[j][1]
            if a>1 and b>1 and a!=b:
                return None
        return v
    if mode.startswith('full'):
        return v
    banks = reach(mode)
    sources = sorted({s for pair in pairs for s in pair if s>1})
    if mode in ('routed','overlap','border'):
        return border.route(v,sources,pairs,('routed','overlap','border').index(mode))
    selected = [0]*6

    def place(i):
        if i==len(sources):
            return True
        for k, allowed in enumerate(banks):
            if not selected[k] and (allowed >> sources[i]) & 1:
                selected[k] = sources[i]
                if place(i+1):
                    return True
                selected[k] = 0
        return False

    if not place(0):
        return None
    indexes = [0,1]+selected
    for i,(d,e) in enumerate(pairs):
        pos = 996*8+80*(i//2)+52+12*(i%2)
        encoded = selected[i] | indexes.index(d)<<6 | indexes.index(e)<<9
        v = (v & ~(4095<<pos)) | encoded<<pos
    return v


def read(path):
    return sum(int(w,16) << (32*i) for i,w in enumerate(path.read_text().split()))


def rtl(mode, source=None):
    src = (source or ROOT/'src/mesh.v').read_text()
    if mode in ('local', 'northwest'):
        import local
        return local.rtl(src, mode == 'northwest')
    start = src.index('  for (ps=0; ps<4*EDGE;')
    end = src.index('`endif',start)
    body = '''
  wire [71:0] pad_cfg;
  wire [5:0] pad_used;
  for (ps=0; ps<6; ps=ps+1) begin: pad_cfg_slice
    assign pad_cfg[12*ps+:12] = edge_cfg_q[80*(ps/2)+52+12*(ps%2)+:12];
    assign pad_used[ps] = edge_cfg_q[80*(ps/2)+40+6*(ps%2)];
  end
'''
    if mode in ('routed','overlap','border'):
        body += border.body(('routed','overlap','border').index(mode))
    elif mode == 'pairs':
        body += '  pad_pairs select_pads(pad_inputs,pad_cfg,pad_used,pad_sources);\n'
    elif mode.startswith('full'):
        low = int(mode[4:]).bit_length()-1
        body += f'''  for (ps=0; ps<12; ps=ps+1) begin: pad_sink
    pad_pick #(.LOW({low})) pick(pad_inputs,pad_cfg[6*ps+:6],pad_sources[ps]);
  end
'''
    else:
        bits = sum(x << (64*i) for i,x in enumerate(reach(mode)))
        body += f"  pad_pool #(.MASK(384'h{bits:096x})) select_pads(pad_inputs,pad_cfg,pad_sources);\n"
    return src[:start]+body+'  endgenerate\n'+src[end:]+'\n'+(HERE/'select.v').read_text()


def build(dest, mode):
    dest.mkdir()
    shutil.copytree(ROOT/'src',dest/'src')
    (dest/'src/mesh.v').write_text(rtl(mode))
    for name in ('Makefile','.venv','experiments'):
        (dest/name).symlink_to(ROOT/name)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('images',type=Path)
    p.add_argument('--build',action='store_true')
    args = p.parse_args()
    images = list(map(read,args.images.glob('*.hex')))
    assert images
    for mode in VARIANTS:
        print(mode, sum(pack(v,mode) is not None for v in images),len(images))
        if args.build:
            build(ROOT/'build/io-study'/mode,mode)
