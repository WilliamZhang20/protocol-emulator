"""Lower GRID15 images to the shared timer and uniform parameter port."""
import argparse
import json
from pathlib import Path

from uniform import LOGIC
from fusion import fuse, read, convert, pairs
from bindings import rebind_functions
from relocate import relocate
from routing import place
from local import put
from pe_usage import SITES
from check_local import decode
from pack import compact
from rx_pages import bind_pages


def validate_bridge(v):
    mode = v >> (8*328) & 63
    d = decode(v, False)
    # Accept only the known bridge pattern. Its reader feeds T5 and the
    # only fabric uses are busy/done back to T3 and T3's tick to T5.
    if (mode not in (39, 47) or (v >> 7801 & 15) != 5
            or d[3*512+192] != 25 or d[3*512+197] != 23 or d[5*512+197] != 14
            or d[3*512+202] or v >> (3*512+400) & 0xffffffff):
        raise ValueError('unexpected bridge')
    uses = sorted(k for k, x in d.items()
                  if isinstance(x, int) and (14 <= x < 18 or 22 <= x < 26))
    if uses != [3*512+192, 3*512+197, 5*512+197]:
        raise ValueError('shared timer or TX lane')



def encode(v, _mode=None, *, mapping=None):
    bridge = v >> (328*8) & 63
    if mapping is not None:
        mapping.update({c:c for c in SITES['timer']})
        for _, timer, _ in pairs(v):
            mapping[timer] = None
    image = relocate(fuse(v), mapping)
    if bridge:
        # Restore the original shifter registers, which the bridge stored
        # in its hex file but did not write to the host parameter port.
        t = 512*3
        timing = image >> (t+368) & 0xffffffff
        validate_bridge(image)
        image = put(image,t+192,15,0)
        image = put(image,t+368,64,0)
        image = put(image,5*512+192,15,0)
        image = put(image,328*8,6,0)
        image = put(image,5*512+160,32,timing)
        image = put(image,5*512+224,2,2)
    image = place(image, mapping)
    for c in range(3,14):
        base = 512*c
        if c == 5 and bridge:
            continue
        if image >> (base+160) & 0xffffffff or image >> (base+224) & 0xffff:
            raise ValueError('occupied sequencer configuration')
        if c in SITES['timer']:
            timing = image >> (base+368) & 0xffffffff
            image = put(image,base+368,32,0)
            control = 1
        else:
            pace = image >> (base+96) & 0x1ffff
            image = put(image,base+96,17,0)
            timing = (pace & 255) | ((pace >> 8 & 255) << 16)
            control = 2*(pace >> 16)
            image = put(image,base+232,8,image >> (base+32) & 255)
            image = put(image,base+32,8,0)
        image = put(image,base+160,32,timing)
        image = put(image,base+224,2,control)
    return compact(image)


def fixtures(src, dest, *, specialized=False):
    placements = {}

    def lower(v, mode):
        mapping = {}
        result = encode(v, mapping=mapping)
        placements[v] = mapping
        return result

    convert(src,dest,'uniform',encode=lower)
    for path in dest.glob('*.hex'):
        bind_pages(path.with_suffix(''))
        v = read(path)
        original = read(src/path.name)
        meta_path = path.with_suffix('.mesh.json')
        meta = json.loads(meta_path.read_text())
        if specialized:
            meta['timer_placement'] = placements[original]
        if specialized or meta.get('functions'):
            rebind_functions(meta, placements[original])
            meta_path.write_text(json.dumps(meta,indent=2))
        if not original >> (328*8) & 1:
            continue
        load = path.with_suffix('.load.json')
        obj = json.loads(load.read_text())
        for reg in range(1,7):
            value = v >> (512*5+368+16*(reg-1)) & 65535
            if value:
                obj['load'].extend(dict(op='write',addr=8216+i,value=x)
                                   for i,x in enumerate((5,reg,value&255,value>>8)))
        load.write_text(json.dumps(obj,indent=2))


def audit_corpus(directory, *, specialized=False):
    paths = sorted(directory.glob('*.hex'))
    if not paths:
        raise ValueError(f'no images in {directory}')
    for path in paths:
        try:
            original = read(path)
            result = encode(original)
            if specialized:
                from capabilities import validate
                validate(result)
            for cell in LOGIC[:3]:
                # Check all LUT words, allowing the eight sink selectors to move.
                mask = ((1 << 144)-1) << 48 | ((1 << 200)-1) << 312
                if (result ^ original) >> (512*cell) & mask:
                    raise ValueError(f'L{cell} LUT changed')
        except ValueError as error:
            raise ValueError(f'{path.name}: {error}') from error
    print(f'Encoded and checked {len(paths)} images')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', type=Path)
    parser.add_argument('dest', type=Path)
    parser.add_argument('fixtures', type=Path, nargs='*')
    args = parser.parse_args()
    specialized = (args.dest/'compact.target').is_file()
    if args.corpus:
        audit_corpus(args.corpus, specialized=specialized)
    if args.fixtures:
        from locality import optimize
        from tempfile import TemporaryDirectory
        for src in args.fixtures:
            with TemporaryDirectory(dir=args.dest) as staging:
                raw = Path(staging)/src.name
                fixtures(src,raw,specialized=specialized)
                optimize(raw,args.dest/src.name,compact=specialized)
