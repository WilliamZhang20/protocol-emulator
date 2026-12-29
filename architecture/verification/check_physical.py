"""Exercise GRID12 anchor checks without launching placement."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from architecture.placement.profile import ROOT, audit_anchors, audit_reset, profile


def check():
    config = profile(ROOT/'src/config.json')
    columns = json.loads(config['MESH_SEED_PE_INSET'])['columns']
    macros = next(iter(config['MACROS'].values()))['instances']
    west, east = sorted(m['location'][0] for m in macros.values())
    assert west + 146.88 <= columns[0][0] and columns[-1][1] <= east
    assert all(b == c for (_, b), (c, _) in zip(columns, columns[1:]))

    def snapshot(status, x, west_x=196000, reverse=False):
        lines = ['UNITS DISTANCE MICRONS 1000 ;']
        for name, macro in macros.items():
            bx, by = (round(n*1000) for n in macro['location'])
            lines.append(f'- {name} RM_IHPSG13_1P_1024x8_c2_bm_bist + FIXED ( {bx} {by} ) FS ;')
        for kind in ('cell_block', 'grid.site'):
            for i in range(12):
                pos = x if (kind, i) == ('grid.site', 7) else round(sum(columns[i%4])*500)
                y = (100000 + (i//4 if reverse else 2-i//4)*150000)
                lines.append(f'- fabric.array.{kind}[{i}].anchor sg13cmos5l_dlhrq_1 '
                             f'+ {status} ( {pos} {y} ) N ;')
        for side, pos in enumerate((west_x, 1500000)):
            lines.append(f'- fabric.integrity[{side}].program_bits.anchor sg13cmos5l_dlhrq_1 '
                         f'+ {status} ( {pos} 200000 ) N ;')
        return '\n'.join(lines)

    with TemporaryDirectory() as temp:
        run = Path(temp)
        pair = run/'reset.def'
        sample = ('- reset_meta sg13cmos5l_dfrbpq_1 + PLACED ( 850000 660000 ) N ;\n'
                  '- reset_sync sg13cmos5l_dfrbpq_1 + PLACED ( 850000 656220 ) FS ;\n'
                  '- meta ( reset_sync D ) ( reset_meta Q ) + USE SIGNAL ;\n')
        pair.write_text(sample)
        audit_reset(pair)
        for bad in (sample.replace('656220', '406000'),
                    sample.replace('+ USE', '( extra D ) + USE')):
            pair.write_text(bad)
            try:
                audit_reset(pair)
            except ValueError:
                pass
            else:
                raise AssertionError('unsafe reset placement accepted')
        # Extend this synthetic last column to the macro edge to test contact.
        columns[-1][1] = east
        config['MESH_SEED_PE_INSET'] = json.dumps(dict(columns=columns,owned_latches=True,anchors=1))
        (run/'resolved.json').write_text(json.dumps(config))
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
        # A fixed unrelated bit cannot substitute for a logic byte guide.
        gpl.write_text(snapshot('FIXED', limit) +
                       '\n- fabric.array.cell_block[0].paired.tile.config_.byte_q[6].stored.bit_[0] '
                       'sg13cmos5l_dlhrq_1 + PLACED ( 240000 410000 ) N ;')
        try:
            audit_anchors(run)
        except ValueError as error:
            assert 'distinct logic bytes' in str(error)
        else:
            raise AssertionError('unrepresented logic byte accepted')
        gpl.write_text(snapshot('FIXED', limit).replace('cell_block[0].anchor',
                            'cell_block[0].anchor2 sg13cmos5l_dlhrq_1 + FIXED ( 230000 410000 ) N ;\n- fabric.array.cell_block[0].anchor'))
        try:
            audit_anchors(run)
        except ValueError as error:
            assert 'owned anchors' in str(error)
        else:
            raise AssertionError('wrong PE anchor count accepted')
        gpl.write_text(snapshot('FIXED', limit, 1500000))
        try:
            audit_anchors(run)
        except ValueError as error:
            assert 'outside its island' in str(error)
        else:
            raise AssertionError('west checker placed beside east bank')
        for x, reverse, reason in [(limit+1, False, 'intersect SRAM'),
                                   (limit-1, False, 'anchor moved'),
                                   (900000, False, 'outside column'),
                                   (limit, True, 'reverse order')]:
            gpl.write_text(snapshot('FIXED', x, reverse=reverse))
            try:
                audit_anchors(run)
            except ValueError as error:
                assert reason in str(error), error
            else:
                raise AssertionError(reason)


if __name__ == '__main__':
    check()
