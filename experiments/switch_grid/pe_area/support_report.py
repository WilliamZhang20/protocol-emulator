"""Compare support placement across dual CRC32 runs of the same netlist."""
import argparse
from pathlib import Path

from strip_report import DIE, inside, read_def, read_labels, read_masters, stats

# The eight production support zones precede the two CRC groups.
SUPPORT = range(115, 123)
EDGE, SERVICE = 115, 122
INTERIOR = (152, 124, 1572, 620)


def measure(groups, interior=INTERIOR):
    if not all(groups.get(k) for k in (*SUPPORT, 123, 124)):
        raise ValueError('expected the dual CRC mesh audit with eight support zones')
    cells = [cell for k in SUPPORT for cell in groups[k]]
    # Sample equal-size windows so spreading a large cluster across a boundary
    # cannot make it disappear from a single fixed-bin heatmap.
    left, bottom, right, top = interior
    peak = 0
    for x in range(left, right - 199, 10):
        strip = [r for r in cells if r[0] < x + 200 and r[0] + r[2] > x]
        for y in range(bottom, top - 199, 10):
            hits = (r for r in strip if r[1] < y + 200 and r[1] + r[3] > y)
            peak = max(peak, inside(hits, (x, y, x+200, y+200)))
    return (inside(cells, interior), inside(groups[SERVICE], interior),
            inside(groups[EDGE], interior), peak, stats(groups)[3])


def render(rows, out):
    import cairo
    img = cairo.ImageSurface(cairo.FORMAT_RGB24, 1600, 185 + 690*len(rows))
    ctx = cairo.Context(img)

    def color(h):
        ctx.set_source_rgb(*(int(h[i:i+2], 16)/255 for i in (0, 2, 4)))

    def label(x, y, text, size, ink='20374f'):
        color(ink)
        ctx.select_font_face('DejaVu Sans', 0, 1)
        ctx.set_font_size(size)
        ctx.move_to(x, y)
        ctx.show_text(text)

    color('ffffff')
    ctx.paint()
    label(45, 51, 'GRID15    /    Dual CRC32 support placement', 35)
    label(45, 103, 'Memory & stream control', 23, 'c24614')
    label(445, 103, 'Edge I/O', 23, '186bb0')
    label(645, 103, 'Other support', 23, '793e9c')
    label(1000, 103, 'Dashed box = measured interior', 22)
    for j, (name, g, values, interior) in enumerate(rows):
        y = 173 + j*690
        label(45, y-15, name, 25)
        label(720, y-15, f'Interior   {values[0]:,.0f} µm²       Peak 200 × 200 µm   {values[3]:,.0f} µm²', 22)
        ctx.save()
        ctx.translate(45, y + DIE[1]*.875)
        ctx.scale(.875, -.875)
        color('f4f6f9')
        ctx.rectangle(0, 0, *DIE)
        ctx.fill()
        ctx.set_antialias(cairo.ANTIALIAS_NONE)
        for k in sorted(g, key=lambda k: k in SUPPORT):
            shade = '793e9c' if k in SUPPORT else 'd1d9df'
            color({SERVICE: 'c24614', EDGE: '186bb0'}.get(k, shade))
            for cell in g[k]:
                ctx.rectangle(*cell)
            ctx.fill()
        color('425870')
        for x in (2.88, 1574.4):
            ctx.rectangle(x, 81, 146.88, 336.46)
        ctx.fill()
        x0, y0, x1, y1 = interior
        ctx.rectangle(x0, y0, x1-x0, y1-y0)
        ctx.set_line_width(2)
        ctx.set_dash([9, 7])
        ctx.stroke()
        ctx.restore()
    label(45, img.get_height()-27, 'Global-route DEF    /    Shared instance labels    /    Wires and unclassified cells omitted', 20)
    img.write_to_png(str(out))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('members', type=Path)
    parser.add_argument('lef', type=Path)
    parser.add_argument('placements', nargs='+', help='label=physical.def')
    parser.add_argument('--png', type=Path)
    parser.add_argument('--top-support', action='append', default=[], metavar='LABEL',
                        help='move the 496 um fabric measurement window down for this label')
    args = parser.parse_args()
    if set(args.top_support) - {pair.split('=', 1)[0] for pair in args.placements}:
        parser.error('unknown top-support placement label')
    labels = read_labels(args.members)
    masters = read_masters(args.lef)
    rows = []
    print('name interior_um2 service_um2 edge_um2 peak_um2 ordered')
    for pair in args.placements:
        name, path = pair.split('=', 1)
        groups = read_def(Path(path), labels, masters)
        interior = (152, 4, 1572, 500) if name in args.top_support else INTERIOR
        values = measure(groups, interior)
        print(name, *map(round, values))
        rows.append((name, groups, values, interior))
    if args.png:
        render(rows, args.png)
