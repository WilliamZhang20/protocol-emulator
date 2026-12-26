"""Attach each selector to three perimeter PEs, plus their inward tracks."""
from architecture.fabric import OWNER, BASE, KINDS, POSITION, active, injection_mask

BORDER = [(0,1,2), (2,3,4), (0,5,10), (4,9,14), (10,11,12), (12,13,14)]


def sites_for(lane, overlap):
    extra = {0:(3,),1:(1,),4:(13,),5:(11,)}
    if overlap == 2:
        extra.update({2:(1,),3:(3,)})
    return BORDER[lane] + (extra.get(lane,()) if overlap else ())

def channels(lane, overlap=True):
    sites = sites_for(lane,overlap)
    for n,site in enumerate(sites):
        if lane in (2,3):
            continue
        source = site+5 if lane<2 else site-5
        for k in range(4):
            slot = (6 if lane<2 else 10)+k
            yield 18+4*n+k,site,source,slot


def free(v, site, slot):
    # A vertical arrival at the outer row cannot continue straight and
    # cannot turn. Check all local consumers before changing an idle link.
    cell = OWNER[site]
    incoming = slot+6
    sel = v >> (512*cell+192)
    if any((sel >> (5*i)) & 31 == incoming for i in range(8 if cell<3 else 6)):
        return False
    if KINDS[cell]=='shifter':
        returns = v >> (512*cell+32)
        if any((returns >> k) & 15 == slot+2 for k in (0,4)):
            return False
    if cell==6 and v >> (512*6+64) & 31 == incoming:
        return False
    if site==3 and any(v >> (512*4+32+5*i) & 31 == incoming for i in range(4)):
        return False
    return True


def choices(v, lane, signal, overlap):
    pos = POSITION[(signal-2)//4]
    bit = (signal-2)%4
    if pos in sites_for(lane,overlap):
        yield 2+4*sites_for(lane,overlap).index(pos)+bit, v
    for code,site,source,slot in channels(lane, overlap):
        if source != pos:
            continue
        shift = 8*BASE[pos]+4*active(pos).index(slot)
        old = v >> shift & 15
        if injection_mask(pos) & (3 << (2*slot)) and v >> (512*OWNER[pos]+2*slot) & 3:
            continue
        if old==1+bit:
            yield code,v
        elif not old and free(v,site,slot):
            yield code,v | ((1+bit)<<shift)


def route(v, sources, pairs, overlap):
    binding = {}

    def visit(i, image):
        if i==len(sources):
            indexes = {s: k+2 for k,(s,_) in binding.items()}
            indexes.update({0:0,1:1})
            for j,(d,e) in enumerate(pairs):
                pos = 996*8+80*(j//2)+52+12*(j%2)
                code = binding.get(j,(0,0))[1]
                encoded = code | indexes[d]<<6 | indexes[e]<<9
                image = (image & ~(4095<<pos)) | encoded<<pos
            return image
        for lane in range(6):
            if lane in binding:
                continue
            for code,updated in choices(image,lane,sources[i],overlap):
                binding[lane] = sources[i],code
                result = visit(i+1,updated)
                if result is not None:
                    return result
                del binding[lane]
        return None

    return visit(0,v)


def body(overlap):
    lines = ["  wire [7:0] edge_lanes;", "  assign edge_lanes[1:0] = 2'b10;"]
    for i,sites in enumerate(BORDER):
        taps = [f'local_tap[{OWNER[k]}]' for k in sites_for(i,overlap)]
        if len(taps)==3:
            taps.append("4'd0")
        links = [f'links[{14*source+slot}]' for _,_,source,slot in channels(i,overlap)]
        pool = ','.join([f"{46-len(links)}'d0"]+links[::-1]+taps[::-1]+["2'b10"])
        lines.append(f'  pad_pick border_{i}({{{pool}}},pad_cfg[{12*i}+:6],edge_lanes[{i+2}]);')
        for k in range(2):
            lines.append(f'  assign pad_sources[{2*i+k}] = edge_lanes[pad_cfg[{12*i+6+3*k}+:3]];')
    return '\n'.join(lines)+'\n'
