"""Compare physical DEF placements using the same post-synthesis CRC membership."""
import argparse
from collections import defaultdict
from pathlib import Path
import re

from channel_strip import BOX

ORDER = [0, 1, 5, 4, 10, 8, 2, 3, 9, 13, 6, 7, 12, 11, 14]
COLORS = ['#337eba', '#10968e', '#c5a05a', '#34465b', '#bfc9d0', '#e21768', '#8a37df']
DIE = (1724.16, 710.64)


def read_labels(path):
    labels={}
    for line in path.read_text().splitlines():
        group,name,w,h=line.split('\t')
        labels[name] = int(group)
    return labels


def read_masters(path):
    masters = {}
    for line in path.read_text().splitlines():
        if line.startswith('MACRO '):
            master=line.split()[1]
        if line.startswith('  SIZE '):
            fields=line.split()
            masters[master]=(float(fields[1]),float(fields[3]))
    return masters


def read_def(path, labels, masters):
    groups = defaultdict(list)
    pattern = re.compile(r'^\s*- (\S+) (\S+) .*?(?:PLACED|FIXED) \( (\d+) (\d+) \)')
    with path.open() as f:
        for line in f:
            if line.startswith('END COMPONENTS'):
                break
            if line.startswith('UNITS DISTANCE MICRONS'):
                units = int(line.split()[3])
            match = pattern.match(line)
            if match and match[1] in labels:
                group = labels[match[1]]
                w,h = masters[match[2]]
                groups[group].append((int(match[3])/units, int(match[4])/units, w, h))
    return groups


def classify(k):
    if k == 124:
        return 6
    if k in (6, 7, 9, 10, 13):
        return 0
    if k in (0, 1, 2):
        return 1
    return 2 if k < 15 else 3 if k < 30 else 5 if k == 123 else 4


def area(boxes):
    return sum(w*h for x, y, w, h in boxes)


def inside(boxes, guide=BOX):
    x0, y0, x1, y1 = guide
    return sum(max(0, min(x+w,x1)-max(x,x0))*max(0, min(y+h,y1)-max(y,y0))
               for x,y,w,h in boxes)


def stats(groups, guide=BOX):
    crc = groups[123]
    crc_area = area(crc)
    def percentile(axis, p):
        total = 0
        for v, weight in sorted((r[axis]+r[axis+2]/2, r[2]*r[3]) for r in crc):
            total += weight
            if total >= p*crc_area:
                return v
    spans = [percentile(k,.95)-percentile(k,.05) for k in (0,1)]
    centroids = {}
    for i in ORDER:
        centroids[i] = [sum((r[k]+r[k+2]/2)*r[2]*r[3] for r in groups[i])/area(groups[i]) for k in (0,1)]
    ordered = sum(centroids[i][0] < centroids[ORDER[j+1]][0] for j,i in enumerate(ORDER) if j%5<4)
    ordered += sum(centroids[i][1] > centroids[ORDER[j+5]][1] for j,i in enumerate(ORDER) if j<10)
    return 100*inside(crc, guide)/area(crc), *spans, ordered


def render(results, out, guides=None):
    import cairo
    rows = len(results)
    img = cairo.ImageSurface(cairo.FORMAT_RGB24, 1600, 195+rows*691)
    ctx = cairo.Context(img)
    def color(c):
        ctx.set_source_rgb(*(int(c[i:i+2],16)/255 for i in (1,3,5)))
    def label(x,y,text,size,bold=False):
        color('#162e42')
        ctx.select_font_face('DejaVu Sans',0,int(bold))
        ctx.set_font_size(size)
        ctx.move_to(x,y)
        ctx.show_text(text)
    color('#ffffff')
    ctx.paint()
    label(44,56,'GRID15 Edge   /   CRC placement',37,True)
    label(1010,55,'Five shifters   /   15 switches',26)
    legend = ['Shifter','Logic','Timer','Switch','Support','CRC + taps']
    if any(124 in groups for _, groups in results):
        legend.append('Aux CRC')
    for i, text in enumerate(legend):
        color(COLORS[i])
        ctx.rectangle(46+i*218,91,25,18)
        ctx.fill()
        label(81+i*218,108,text,21)
    for j,(name,groups) in enumerate(results):
        boxes = guides[j] if guides else [BOX]
        pct,w,h,order = stats(groups, boxes[0])
        y0 = 176+691*j
        label(45,y0-16,name,26,True)
        text = f'{pct:.1f}% of CRC area inside box     ·     5th–95th percentiles: {w:.0f} × {h:.0f} µm'
        if guides:
            text = f'Main in guide  {pct:.1f}%'
            if len(boxes) == 2:
                aux = groups[124]
                text += f'     ·     Aux in guide  {100*inside(aux, boxes[1])/area(aux):.1f}%'
            text += f'     ·     PE order  {order}/22'
        label(630,y0-16,text,21)
        ctx.save()
        ctx.translate(45,y0+DIE[1]*.875)
        ctx.scale(.875,-.875)
        color('#f3f6f8')
        ctx.rectangle(0,0,*DIE)
        ctx.fill()
        for x in (2.88,1574.4):
            color('#3a5267')
            ctx.rectangle(x,81,146.88,336.46)
            ctx.fill()
        ctx.set_antialias(cairo.ANTIALIAS_NONE)
        for k in sorted(groups, key=lambda k: {4:-1,5:6}.get(classify(k),classify(k))):
            color(COLORS[classify(k)])
            for x,y,w,h in groups[k]:
                ctx.rectangle(x,y,w,h)
            ctx.fill()
        color('#7b1444')
        ctx.set_line_width(3)
        ctx.set_dash([8,5])
        for x0, y1, x1, y2 in boxes:
            ctx.rectangle(x0, y1, x1-x0, y2-y1)
        ctx.stroke()
        ctx.restore()
        for x in (77,1452):
            ctx.set_source_rgb(1,1,1)
            ctx.move_to(x, y0+410)
            ctx.show_text('SRAM')
    label(45,165+691*rows,'Dashed boxes show placement guides. Colours follow inferred cell groups. Unclassified cells and wires are omitted.',21)
    img.write_to_png(str(out))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('members',type=Path)
    parser.add_argument('lef',type=Path,help='standard cell LEF used for the run')
    parser.add_argument('placements',nargs='+',help='label=physical.def')
    parser.add_argument('--png',type=Path)
    args=parser.parse_args()
    labels = read_labels(args.members)
    masters = read_masters(args.lef)
    print('variant cells crc_um2 inside_pct width90 height90 ordered pe_inside_um2')
    results=[]
    for pair in args.placements:
        name,path=pair.split('=',1)
        groups=read_def(Path(path),labels,masters)
        results.append((name,groups))
        print(name,len(groups[123]),round(area(groups[123])),*[round(v,2) for v in stats(groups)],
              round(sum(inside(groups[k]) for k in ORDER)))
    if args.png:
        render(results,args.png)
