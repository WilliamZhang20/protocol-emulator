"""Score a LibreLane run at one stage using the repository's locality tools.

python3 score.py RUN_DIR STAGE_PREFIX OUTPUT_DIR TECH.lef STDCELL.lef
"""
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys

TOOLS = Path(__file__).resolve().parents[3] / 'tools/locality'
sys.path.insert(0, str(TOOLS))
import measure


def dma_drivers(deffile, svg):
    # Restrict attribution to the same named engine state nets in each layout.
    (width,height), components, nets = measure.read_def(deffile)
    points = {g: {} for g in ('reader','writer','reader2','writer2')}
    for name, _, drivers in nets:
        m = re.match(r'^fabric\.(reader2?|writer2?)\.', name)
        if m:
            for inst in drivers:
                if inst in components and '_df' in components[inst][0]:
                    points[m[1]][inst] = components[inst][1:]
    # Follow shade.py's scale in the existing die-coordinate group.
    scale = 1000/width
    overlay = [f'<rect x="{420*scale}" y="{(height-124)*scale}" width="{900*scale}" '
               f'height="{120*scale}" fill="none" stroke="black" stroke-dasharray="6 4"/>']
    for i, colour in enumerate(("#ffdd24","#04ddff")):
        overlay.append(f'<rect x="1030" y="{370+22*i}" width="15" height="15" '
                       f'fill="{colour}" stroke="black"/>'
                       f'<text x="1052" y="{383+22*i}" font-size="14">DMA {i+1} registers</text>')
        for group, coords in points.items():
            if group.endswith("2") != bool(i):
                continue
            for x,y in coords.values():
                overlay.append(f'<circle cx="{x*scale:.1f}" cy="{(height-y)*scale:.1f}" '
                               f'r="3.4" fill="{colour}" stroke="black" stroke-width="0.8"/>')
    draw = svg.read_text()
    assert draw.count('</g></svg>') == 1
    svg.write_text(draw.replace('</g></svg>', '\n'.join(overlay)+'</g></svg>'))

    def stats(group, second):
        left, right = (1030, 1320) if second else (420, 710)
        x,y = zip(*group.values())
        return dict(count=len(x), x=round(statistics.mean(x)), y=round(statistics.mean(y)),
                    split_box=sum(left<=a<=right and 4<=b<=124 for a,b in group.values()),
                    inside=sum(420<=a<=1320 and 4<=b<=124 for a,b in group.values()))
    return {group: stats(p, group.endswith("2")) for group,p in points.items()}


def score(run, stage, out, lefs):
    deffile, = run.glob(f'{stage}-*/*.def')
    out.mkdir(exist_ok=True, parents=True)
    base = out / (run.name+'-'+stage)
    cmd = [sys.executable, TOOLS/'measure.py', deffile, *lefs, '--json', base.with_suffix('.json')]
    text = subprocess.check_output(cmd, text=True)
    base.with_suffix('.txt').write_text(text)
    data = json.loads(base.with_suffix('.json').read_text())
    cmd = [sys.executable, TOOLS/'shade.py', deffile, base.with_suffix('.svg'), *lefs]
    switches = subprocess.check_output(cmd, text=True)
    base.with_suffix('.sw').write_text(switches)
    assert switches.count('off by')==8 and sum(g.startswith('cell') for g in data['groups'])==15
    mean, peak = map(int,re.search(r'mean (\d+) um, max (\d+) um', switches).groups())
    dma = dma_drivers(deffile, base.with_suffix(".svg"))
    summary = dict(run=run.name, stage=stage, rho=round(data['spearman_grid_vs_centroid'],4),
                   purity=round(data['purity'],4), neighbours=round(data['neighbour_centroid_um']),
                   offset_mean=mean, offset_max=peak, dma=dma,
                   inside=sum(x['inside'] for x in dma.values()), total=sum(x['count'] for x in dma.values()))
    if any(int(p.name.split('-')[0]) <= int(stage) for p in run.glob('*-openroad-globalrouting')):
        grt, = run.glob('*-openroad-globalrouting/openroad-globalrouting.log')
        rows = re.findall(r'^Total\s+\d+\s+\d+\s+[\d.]+%\s+\d+\s*/\s*\d+\s*/\s*(\d+)',grt.read_text(),re.M)
        summary['overflow'] = int(rows[-1])
        summary['wire_um'] = json.loads((grt.parent/'state_out.json').read_text())['metrics']['global_route__wirelength']
    for step in ('resizertimingpostcts','resizertimingpostgrt'):
        for f in run.glob(f'*-openroad-{step}/openroad-{step}.log'):
            if int(f.parent.name.split('-')[0])>int(stage):
                continue
            for line in f.read_text().splitlines():
                if line.lstrip().startswith('final |'):
                    fields = line.split('|')
                    if len(fields)==11:
                        summary[step+'_setup']=float(fields[7])
                    if len(fields)==8:
                        summary[step+'_hold']=float(fields[5])
    base.with_suffix('.summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    return summary


if __name__=='__main__':
    print(json.dumps(score(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]),sys.argv[4:])))
