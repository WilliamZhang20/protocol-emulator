"""Check extracted timing and electrical limits at every configured corner."""
import json
import math
from pathlib import Path
import sys


def check(run):
    step, = run.glob('*-openroad-stapostpnr')
    corners = json.loads((step / 'config.json').read_text())['STA_CORNERS']
    metrics = json.loads((step / 'state_out.json').read_text())['metrics']
    if not corners:
        raise ValueError('Missing timing corners')
    clean = True
    for key in ('route__drc_errors', 'antenna__violating__nets', 'antenna__violating__pins'):
        print(key, metrics[key])
        clean &= metrics[key] == 0
    for corner in corners:
        suffix = '__corner:' + corner
        slack = [float(metrics[f'timing__{kind}__ws' + suffix]) for kind in ('setup', 'hold')]
        counts = [metrics[f'design__max_{kind}_violation__count' + suffix]
                  for kind in ('slew', 'fanout', 'cap')]
        missing = metrics['timing__unannotated_net_filtered__count' + suffix]
        print(f'{corner}  setup {slack[0]:.4f} ns  hold {slack[1]:.4f} ns  '
              f'slew {counts[0]}  fanout {counts[1]}  cap {counts[2]}  unannotated {missing}')
        if any(counts):
            for line in (step / corner / 'checks.rpt').read_text().splitlines():
                if '(VIOLATED)' in line:
                    print(' ', line)
        clean &= all(math.isfinite(s) and s >= 0 for s in slack)
        clean &= all(n == 0 for n in counts) and missing == 0
    return clean


if __name__ == '__main__':
    sys.exit(0 if check(Path(sys.argv[1])) else 1)
