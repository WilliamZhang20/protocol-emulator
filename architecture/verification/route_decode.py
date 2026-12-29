"""Independent checks on actor dependencies and the emitted routing bytes."""
from architecture.interconnect.pins import LOGIC, TEMPORAL, service_rows
from architecture.interconnect.fabric import SWITCH_BASE, TILES, Tap


def origin(image, site, selector):
    """Walk the physical encoding backwards without calling the XY router."""
    if (20 <= selector <= 31 or 52 <= selector <= 55) and site not in (0,1,4):
        raise ValueError(f'disconnected I/O selector at site {site}')
    if selector < 2 or 20 <= selector < 62:
        return selector
    if 2 <= selector < 6:
        return Tap(site, selector-2)
    lane = selector-6
    seen = set()
    while 0 <= lane < 14:
        row, col = divmod(site, 4)
        if lane < 3:
            previous = site-1 if col else None
        elif lane < 6:
            previous = site+1 if col<3 else None
        elif lane < 10:
            previous = site+4 if row<2 else None
        else:
            previous = site-4 if row else None
        if previous is None and site in (4,7,8,11) and lane in range(3*int(col==3),3*int(col==3)+3):
            side = "east" if col else "west"
            names = ("tx_data","tx_valid","rx_room") if row == 1 else ("crc_data","crc_pending","crc_fault")
            return f"{side}.{names[lane%3]}"
        if previous is None or (site,lane) in seen:
            break
        seen.add((site,lane))
        site = previous
        code = image[SWITCH_BASE+7*site+lane//2] >> (4*(lane%2)) & 15
        if site in (0,1,4) and ((lane < 3 and code == 8) or (10 <= lane < 13 and code == 15)):
            field = (6 if site == 1 else 3) + lane % 10
            index = image[SWITCH_BASE+7*site+field//2] >> (4*(field%2)) & 15
            return index+20 if index < 12 else index+40
        if 1 <= code <= 4:
            return Tap(site,code-1)
        if code < 5 or code > (7 if lane<6 else 14):
            break
        k = code-5
        if lane < 6:
            lane = 3*(lane//3)+k
        else:
            lane = k+4 if lane>=10 and k>=6 else k
    raise ValueError(f'disconnected or cyclic route at site {site}, lane {lane}')


def input_origin(image, site, port):
    offset = site*64+24
    sel = int.from_bytes(image[offset:offset+7],'little') >> (6*port) & 63
    row = (LOGIC if TILES[site] == "L" else TEMPORAL)[port]
    if 12 <= sel < 16:
        base = site*64 + (3 if TILES[site]=="L" else 14)
        gpio = int.from_bytes(image[base:base+2], "little") >> (4*(sel-12)) & 15
        return origin(image,site,gpio+20 if gpio < 12 else gpio+40)
    if sel >= len(row):
        raise ValueError("unconnected PE pin")
    sel = row[sel]
    if sel >= 14:
        base = site*64 + (0 if TILES[site]=="L" else 10)
        event = int.from_bytes(image[base+1:base+3], "little") >> (5*(sel-14)) & 31
        row = service_rows(site, TILES[site]=='L')[sel-14]
        if event >= len(row):
            raise ValueError("reserved service selection")
        sel = row[event]
    elif sel >= 10:
        sel = (6,9,12 if site < 8 else 16,13 if site < 4 else 16 if site < 8 else 17)[sel-10]
    elif sel >= 6:
        base = site*64 + (0 if TILES[site]=='L' else 10)
        code = int.from_bytes(image[base:base+2], 'little')
        # Decode independently of lane assignment and the PEak kernel.
        banks = ((1,2,4,5), (1,4,5,2), (7,8,9,12), (8,11,12,13))
        k = sel-6
        pick = (code >> (2*k)) & 3
        if pick >= len(banks[k]):
            raise ValueError('reserved CB selection')
        sel = 6 + banks[k][pick]
    return origin(image,site,sel)
