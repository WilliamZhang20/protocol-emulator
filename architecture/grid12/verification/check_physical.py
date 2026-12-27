"""Exercise GRID12 anchor checks without launching placement."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from architecture.grid12.placement.profile import ROOT, audit_anchors, profile


def check():
    config = profile(ROOT/'src/config.json')
    columns = json.loads(config['MESH_SEED_PE_INSET'])['columns']
    macros = next(iter(config['MACROS'].values()))['instances']
    west, east = sorted(m['location'][0] for m in macros.values())
    assert west + 146.88 <= columns[0][0] and columns[-1][1] <= east
    assert all(b == c for (_, b), (c, _) in zip(columns, columns[1:]))

    def snapshot(status, x):
        lines = ['UNITS DISTANCE MICRONS 1000 ;']
        for name, macro in macros.items():
            bx, by = (round(n*1000) for n in macro['location'])
            lines.append(f'- {name} RM_IHPSG13_1P_1024x8_c2_bm_bist + FIXED ( {bx} {by} ) FS ;')
        for kind in ('cell_block', 'grid.site'):
            for i in range(12):
                pos = x if (kind, i) == ('grid.site', 7) else 200000 + 10000*i
                lines.append(f'- fabric.array.{kind}[{i}].anchor sg13cmos5l_dlhrq_1 '
                             f'+ {status} ( {pos} 200000 ) N ;')
        return '\n'.join(lines)

    with TemporaryDirectory() as temp:
        run = Path(temp)
        gpl = run/'31-openroad-globalplacement'/'chip.def'
        released = run/'32-project-restoreobstructions'/'chip.def'
        gpl.parent.mkdir()
        released.parent.mkdir()
        # Exact boundary contact is legal. One DBU further overlaps the SRAM
        # even though the anchor origin is still outside the macro.
        limit = round(east*1000) - 7200
        gpl.write_text(snapshot('FIXED', limit))
        released.write_text(snapshot('PLACED', limit))
        audit_anchors(run)
        for x, reason in [(limit+1, 'intersect SRAM'), (limit-1, 'anchor moved')]:
            gpl.write_text(snapshot('FIXED', x))
            try:
                audit_anchors(run)
            except ValueError as error:
                assert reason in str(error), error
            else:
                raise AssertionError(reason)


if __name__ == '__main__':
    check()
