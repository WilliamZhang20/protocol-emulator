"""Make a Markdown comparison using score.py results and rsta.sh logs."""
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/'dma_placement'))
from support_counts import counts
from groups import cases
from balance import cases as balanced


def row(folder, name):
    tag = 'r'+name
    f = folder/'results'/f'{tag}-22.summary.json'
    if not f.is_file():
        return
    a = json.loads(f.read_text())
    sta = (folder/f'{tag}-22.sta').read_text()
    assert 'Estimating global route RC' in sta
    slack = re.findall(r'([\d.-]+) +slack \(', sta)
    assert len(slack) == 6
    inside = list(counts(folder/'src/runs'/tag, '22'))
    label = 'New' if folder.name=='support' else 'Base'
    fields = [label, name, a['rho'], a['offset_mean'], a['offset_max'],
              *(f'{n}/{total}' for n,total in inside), a['inside'], a['overflow'],
              round(a['wire_um']/1e6, 3), slack[2], slack[1]]
    print('|', ' | '.join(map(str, fields)), '|')


if __name__=='__main__':
    print('| Support | Case | PE ρ | Mean µm | Max µm | Edge | Host | Store | Latches | DMA | Overflow | Wire m | Setup ns | Hold ns |')
    print('|---|---|'+'---:|'*12)
    for folder in map(Path,sys.argv[1:]):
        for name in ['ten', *cases, *balanced]:
            row(folder, name)
